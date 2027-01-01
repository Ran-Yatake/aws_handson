"""ポリシーの重なりを、手元で試す道具（AWS には接続しません。料金もかかりません）。

SCP・RCP・リソースベースのポリシー・ID ベースのポリシー・境界・セッションポリシーを
順番に調べ、「どの段で止まったか」を表示します。

★ 本物の AWS の評価の「一部だけ」をまねた、勉強用の道具です。
  まねていないもの:
    - ロールの信頼ポリシーと KMS のキーポリシー（特別なきまりがある）
    - VPC エンドポイントのポリシー、AssumeRoot のセッション
    - ポリシー変数（${aws:username} など）
    - サービスごとの細かい違い（1 回の操作で、いくつの資源の権限を調べるか、など）
  対応していない書き方を見つけたときは、まちがった答えを出さずに、エラーで止まります。
  本番のポリシーは、IAM Policy Simulator と、試し用の OU で必ず確かめてください。

使い方:
  python policy_lab.py tree                 組織の形と、付いているポリシーを見る
  python policy_lab.py list                 練習問題の一覧
  python policy_lab.py run 03               1 問を判定して、理由を見る
  python policy_lab.py run 03 --guess deny  自分の予想を書いてから、答え合わせをする
  python policy_lab.py run all              全部の問題を判定する
  python policy_lab.py check my.json        自分で書いた問題を判定する
  python policy_lab.py tree --org my-organization.json
                                            自分で考えた組織の形を見る（check でも使える）
  python policy_lab.py lint ../policies/scp/guard-region.json --type scp
                                            書き方のまちがいと文字数を調べる
"""
from __future__ import annotations

import argparse
import fnmatch
import ipaddress
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
POLICY_DIR = BASE / "policies"
LAB_DIR = BASE / "lab"

# AWS が用意しているポリシー。ファイルにせず、ここで決めておく
MANAGED = {
    "FullAWSAccess": {
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}],
    },
    "RCPFullAWSAccess": {
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Principal": "*", "Action": "*", "Resource": "*"}],
    },
}

# RCP を有効にすると、RCPFullAWSAccess がすべての段に自動で付く（外せない）
DEFAULT_RCP = ["RCPFullAWSAccess"]

# ポリシーの種類ごとの、文字数の上限（2026 年 12 月時点の Organizations の公式ドキュメント）
SIZE_LIMIT = {"scp": 10240, "rcp": 5120}


# サインインした人のリクエストには、いつも付いている条件キー（小文字で書く）
ALWAYS_PRESENT = {"aws:principalarn", "aws:principalaccount", "aws:requestedregion", "aws:securetransport"}


class UnsupportedPolicy(Exception):
    """この道具が対応していない書き方。まちがった答えを出さないために止める。"""


# ----------------------------------------------------------------------
# 1. 文字のくらべ方
# ----------------------------------------------------------------------
def as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def glob_match(pattern: str, text: str) -> bool:
    """* は 0 文字以上、? は 1 文字。fnmatch の [ ] は使わないので、文字どおりに扱う。"""
    return fnmatch.fnmatchcase(text, pattern.replace("[", "[[]"))


def action_match(pattern: str, action: str) -> bool:
    """アクション名は、大文字と小文字を区別しない。"""
    return glob_match(pattern.lower(), action.lower())


def arn_match(pattern: str, arn: str) -> bool:
    """ARN は : で 6 つに分けて、部分ごとにくらべる（* は : をまたがない。最後の部分だけは例外）。"""
    if pattern == "*":
        return True
    p, a = pattern.split(":", 5), arn.split(":", 5)
    if len(p) != 6:
        raise UnsupportedPolicy(f"ARN は : で区切った 6 つの部分を全部書いてください: {pattern}")
    if len(a) != 6:
        return False
    return all(glob_match(x, y) for x, y in zip(p, a))


# ----------------------------------------------------------------------
# 2. 条件（Condition）
# ----------------------------------------------------------------------
def _bool(v) -> str:
    return str(v).lower()


# 名前: (1 つの値どうしをくらべる関数, 「〜でない」の仲間か)
OPERATORS = {
    "StringEquals": (lambda want, got: want == got, False),
    "StringNotEquals": (lambda want, got: want == got, True),
    "StringEqualsIgnoreCase": (lambda want, got: want.lower() == got.lower(), False),
    "StringNotEqualsIgnoreCase": (lambda want, got: want.lower() == got.lower(), True),
    "StringLike": (glob_match, False),
    "StringNotLike": (glob_match, True),
    "ArnEquals": (arn_match, False),
    "ArnLike": (arn_match, False),
    "ArnNotEquals": (arn_match, True),
    "ArnNotLike": (arn_match, True),
    "Bool": (lambda want, got: _bool(want) == _bool(got), False),
    "NumericEquals": (lambda want, got: float(got) == float(want), False),
    "NumericNotEquals": (lambda want, got: float(got) == float(want), True),
    "NumericLessThan": (lambda want, got: float(got) < float(want), False),
    "NumericLessThanEquals": (lambda want, got: float(got) <= float(want), False),
    "NumericGreaterThan": (lambda want, got: float(got) > float(want), False),
    "NumericGreaterThanEquals": (lambda want, got: float(got) >= float(want), False),
    "IpAddress": (lambda want, got: ipaddress.ip_address(got) in ipaddress.ip_network(want), False),
    "NotIpAddress": (lambda want, got: ipaddress.ip_address(got) in ipaddress.ip_network(want), True),
}


def condition_match(condition: dict | None, context: dict) -> bool:
    """条件の全部が真なら True。キーの名前は、大文字と小文字を区別しない。"""
    ctx = {k.lower(): v for k, v in context.items()}
    for raw_op, pairs in (condition or {}).items():
        op, quantifier = raw_op, None
        if ":" in raw_op:
            quantifier, op = raw_op.split(":", 1)
            if quantifier not in ("ForAllValues", "ForAnyValue"):
                raise UnsupportedPolicy(f"対応していない書き方です: {raw_op}")
        if_exists = op.endswith("IfExists")
        op = op.removesuffix("IfExists")
        if op != "Null" and op not in OPERATORS:
            raise UnsupportedPolicy(f"対応していない条件の演算子です: {raw_op}")
        for key, wanted in pairs.items():
            wanted = [str(w) for w in as_list(wanted)]
            if any("${" in w for w in wanted):
                raise UnsupportedPolicy(f"ポリシー変数には対応していません: {wanted}")
            got = ctx.get(key.lower())
            if op == "Null":  # Null: "true" は「キーがないこと」を求める
                if (_bool(wanted[0]) == "true") != (got is None):
                    return False
                continue
            if not _one_key(op, quantifier, if_exists, wanted, got):
                return False
    return True


def _one_key(op: str, quantifier: str | None, if_exists: bool, wanted: list[str], got) -> bool:
    compare, negative = OPERATORS[op]
    if got is None or got == []:
        if quantifier == "ForAllValues":
            return True   # 値が 1 つもないときは「全部が条件に合う」とみなされる（落とし穴）
        if quantifier == "ForAnyValue":
            return if_exists
        # キーがないとき: ふつうは偽。「〜でない」の仲間と IfExists は真
        return negative or if_exists

    def ok(value) -> bool:
        hit = any(compare(w, str(value)) for w in wanted)
        return not hit if negative else hit

    values = as_list(got)
    if quantifier == "ForAnyValue":
        return any(ok(v) for v in values)
    if quantifier is None and len(values) > 1:
        raise UnsupportedPolicy("値が複数あるキーには、ForAllValues か ForAnyValue を付けてください")
    return all(ok(v) for v in values)


# ----------------------------------------------------------------------
# 3. 1 つの文（Statement）が、リクエストに当たるか
# ----------------------------------------------------------------------
@dataclass
class Request:
    action: str
    resource: str
    context: dict
    principal: dict
    principal_arn: str
    session_arn: str | None
    principal_account: str      # アカウントの呼び名（dev など）
    principal_account_id: str
    resource_account: str
    resource_account_id: str


def statement_match(st: dict, req: Request) -> bool:
    if "Action" in st:
        hit = any(action_match(p, req.action) for p in as_list(st["Action"]))
    else:
        hit = not any(action_match(p, req.action) for p in as_list(st["NotAction"]))
    if not hit:
        return False
    if "Resource" in st:
        hit = any(arn_match(p, req.resource) for p in as_list(st["Resource"]))
    elif "NotResource" in st:
        hit = not any(arn_match(p, req.resource) for p in as_list(st["NotResource"]))
    return hit and condition_match(st.get("Condition"), req.context)


@dataclass
class Hit:
    policy: str
    sid: str
    effect: str
    how: str = ""     # リソースベースのポリシーで、だれを名指ししたか


def find_hits(names: list[str], req: Request, load) -> list[Hit]:
    hits = []
    for name in names:
        for i, st in enumerate(as_list(load(name)["Statement"])):
            if statement_match(st, req):
                hits.append(Hit(name, st.get("Sid", f"{i + 1} 番目の文"), st["Effect"]))
    return hits


def principal_match(spec, req: Request) -> str | None:
    """リソースベースのポリシーの Principal が、だれを指しているかを返す。"""
    if spec == "*":
        return "everyone"
    for kind, values in spec.items():
        if kind not in ("AWS", "Service"):
            raise UnsupportedPolicy(f"対応していない Principal です: {kind}")
        for v in as_list(values):
            if kind == "Service":
                if v == req.principal.get("service"):
                    return "service"
                continue
            if v == "*":
                return "everyone"
            if v in (req.principal_account_id, f"arn:aws:iam::{req.principal_account_id}:root"):
                return "account"
            if v == req.session_arn:
                return "session"
            if v == req.principal_arn:
                return req.principal["type"]
    return None


# ----------------------------------------------------------------------
# 4. 組織の形
# ----------------------------------------------------------------------
class Organization:
    def __init__(self, data: dict, override: dict | None = None):
        self.data = json.loads(json.dumps(data))  # 元のデータを書きかえないようにコピーする
        self.org_id = data["orgId"]
        self.management = data["managementAccount"]
        self.levels: dict[str, list[dict]] = {}
        for ou, change in (override or {}).items():
            node = self._find(self.data["root"], ou)
            if node is None:
                raise ValueError(f"OU が見つかりません: {ou}")
            node.update(change)
        self._walk(self.data["root"], [])

    def _find(self, node: dict, name: str) -> dict | None:
        if node["name"] == name:
            return node
        for child in node.get("children", []):
            if found := self._find(child, name):
                return found
        return None

    def _walk(self, node: dict, path: list[dict]) -> None:
        here = path + [{"name": node["name"], "scp": node.get("scp", []), "rcp": node.get("rcp", DEFAULT_RCP)}]
        for acct in node.get("accounts", []):
            direct = self.data["accounts"][acct]
            self.levels[acct] = here + [
                {"name": f"アカウント {acct}", "scp": direct.get("scp", ["FullAWSAccess"]), "rcp": direct.get("rcp", DEFAULT_RCP)}
            ]
        for child in node.get("children", []):
            self._walk(child, here)

    def is_member(self, account: str) -> bool:
        return account in self.levels and account != self.management

    def in_org(self, account: str) -> bool:
        return account in self.levels

    def account_id(self, account: str) -> str:
        for group in ("accounts", "externalAccounts"):
            if account in self.data.get(group, {}):
                return self.data[group][account]["id"]
        raise ValueError(f"アカウントが見つかりません: {account}")


# ----------------------------------------------------------------------
# 5. 判定
# ----------------------------------------------------------------------
@dataclass
class Step:
    layer: str
    result: str      # "ok" / "deny" / "skip"
    detail: str


@dataclass
class Decision:
    allowed: bool
    reason: str
    steps: list[Step] = field(default_factory=list)


def build_request(sc: dict, org: Organization) -> Request:
    pr = sc["principal"]
    acct = pr.get("account", "")
    acct_id = org.account_id(acct) if acct else ""
    session = None
    if pr["type"] == "root":
        arn = f"arn:aws:iam::{acct_id}:root"
    elif pr["type"] == "user":
        arn = f"arn:aws:iam::{acct_id}:user/{pr['name']}"
    elif pr["type"] == "service":
        arn = pr["service"]
    elif pr["type"] in ("role", "service-linked-role"):
        arn = f"arn:aws:iam::{acct_id}:role/{pr['name']}"
        session = f"arn:aws:sts::{acct_id}:assumed-role/{pr['name']}/{pr.get('session', 'demo')}"
    else:
        raise UnsupportedPolicy(f"対応していない種類の相手です: {pr['type']}")
    ctx = {
        "aws:PrincipalArn": arn,
        "aws:RequestedRegion": sc.get("region", "ap-northeast-1"),
        "aws:SecureTransport": "true",
        "aws:PrincipalIsAWSService": "true" if pr["type"] == "service" else "false",
    }
    if acct:
        ctx["aws:PrincipalAccount"] = acct_id
        if org.in_org(acct):
            ctx["aws:PrincipalOrgID"] = org.org_id
    ctx.update(sc.get("context", {}))
    res_acct = sc.get("resourceAccount", acct)
    return Request(sc["action"], sc["resource"], ctx, pr, arn, session, acct, acct_id,
                   res_acct, org.account_id(res_acct))


def evaluate(sc: dict, org: Organization, load) -> Decision:
    """1 つのリクエストを判定する。公式ドキュメントの評価の順番に合わせている。"""
    req = build_request(sc, org)
    pr = req.principal
    steps: list[Step] = []

    # どの種類のポリシーが関係するかを決める
    scp_reason = None
    if pr["type"] == "service":
        scp_reason = "相手が AWS のサービスなので、SCP は関係しない"
    elif not org.in_org(req.principal_account):
        scp_reason = "相手は組織の外のアカウントなので、自分たちの SCP は効かない"
    elif req.principal_account == org.management:
        scp_reason = "管理アカウントの人には、SCP は効かない"
    elif pr["type"] == "service-linked-role":
        scp_reason = "サービスにリンクされたロールには、SCP は効かない"
    rcp_reason = None
    if not org.is_member(req.resource_account):
        rcp_reason = "管理アカウントの資源には、RCP は効かない"
    elif pr["type"] == "service-linked-role":
        rcp_reason = "サービスにリンクされたロールの呼び出しには、RCP は効かない"

    scp_levels = [] if scp_reason else org.levels[req.principal_account]
    rcp_levels = [] if rcp_reason else org.levels[req.resource_account]
    identity = pr.get("identity", [])
    boundary = pr.get("boundary")
    session = pr.get("sessionPolicy")
    resource_policy = sc.get("resourcePolicy")

    # --- 段 1: 明示的な Deny を、全部のポリシーから探す ---
    groups = [("RCP", lv["name"], lv["rcp"]) for lv in rcp_levels]
    groups += [("SCP", lv["name"], lv["scp"]) for lv in scp_levels]
    groups += [("ID ベースのポリシー", "", identity)]
    groups += [("境界", "", [boundary] if boundary else [])]
    groups += [("セッションポリシー", "", [session] if session else [])]
    for layer, where, names in groups:
        for h in find_hits(names, req, load):
            if h.effect == "Deny":
                at = f"{where} に付けた " if where else ""
                steps.append(Step("明示的な拒否（Deny）", "deny", f"{layer}：{at}{h.policy} の {h.sid} が当たった"))
                return Decision(False, f"{layer} の Deny（{h.policy} / {h.sid}）", steps)
    resource_hits: list[Hit] = []
    if resource_policy:
        for i, st in enumerate(as_list(load(resource_policy)["Statement"])):
            who = principal_match(st["Principal"], req)
            if who and statement_match(st, req):
                hit = Hit(resource_policy, st.get("Sid", f"{i + 1} 番目の文"), st["Effect"], who)
                if hit.effect == "Deny":
                    steps.append(Step("明示的な拒否（Deny）", "deny", f"リソースベースのポリシー：{hit.policy} の {hit.sid} が当たった"))
                    return Decision(False, f"リソースベースのポリシーの Deny（{hit.policy} / {hit.sid}）", steps)
                resource_hits.append(hit)
    steps.append(Step("明示的な拒否（Deny）", "ok", "当たる Deny はない"))

    # --- 段 2・3: RCP と SCP。上からすべての段に Allow が必要 ---
    for layer, reason, levels, key in (("RCP", rcp_reason, rcp_levels, "rcp"), ("SCP", scp_reason, scp_levels, "scp")):
        if reason:
            steps.append(Step(layer, "skip", reason))
            continue
        for lv in levels:
            if not any(h.effect == "Allow" for h in find_hits(lv[key], req, load)):
                steps.append(Step(layer, "deny", f"{lv['name']} の段に、このアクションを許可する文がない"))
                return Decision(False, f"{layer} の許可が {lv['name']} で途切れている", steps)
        names = " → ".join(lv["name"] for lv in levels)
        steps.append(Step(layer, "ok", f"どの段でも許可されている（{names}）"))

    # --- 段 4: リソースベースのポリシー ---
    same_account = req.principal_account == req.resource_account
    direct = {h.how for h in resource_hits if h.how != "account"}
    if not resource_policy:
        steps.append(Step("リソースベースのポリシー", "skip", "付いていない"))
    elif resource_hits:
        h = resource_hits[0]
        steps.append(Step("リソースベースのポリシー", "ok", f"{h.policy} の {h.sid} が許可している"))
    else:
        steps.append(Step("リソースベースのポリシー", "skip" if same_account else "deny", f"{resource_policy} に、この相手を許可する文がない"))

    if pr["type"] == "service":  # AWS のサービスには ID ベースのポリシーがない
        if "service" in direct:
            return Decision(True, "リソースベースのポリシーがサービスを許可している", steps)
        return Decision(False, "リソースベースのポリシーが、このサービスを許可していない", steps)

    if not same_account and not resource_hits:
        return Decision(False, "アカウントをまたぐのに、持ち主の側（リソースベースのポリシー）の許可がない", steps)
    if same_account and "everyone" in direct:
        raise UnsupportedPolicy('同じアカウントの中での Principal "*" の許可は、この道具では判定しません')

    # 同じアカウントなら、リソースベースのポリシーが直接名指しした相手は、ID ベースの Allow がなくてもよい
    skip_identity = same_account and bool(direct & {"role", "user", "session"})
    skip_boundary = same_account and bool(direct & {"user", "session"})
    skip_session = same_account and "session" in direct

    # --- 段 5: ID ベースのポリシー ---
    if pr["type"] == "root":
        steps.append(Step("ID ベースのポリシー", "skip", "ルートユーザーは、アカウントの中では最初からすべて許可されている"))
    elif skip_identity:
        steps.append(Step("ID ベースのポリシー", "skip", "リソースベースのポリシーが、この相手を直接許可している"))
    else:
        allow = [h for h in find_hits(identity, req, load) if h.effect == "Allow"]
        if not allow:
            what = "・".join(identity) if identity else "ポリシーが 1 つも付いていない"
            steps.append(Step("ID ベースのポリシー", "deny", f"許可する文がない（{what}）"))
            return Decision(False, "ID ベースのポリシーに Allow がない（暗黙の拒否）", steps)
        steps.append(Step("ID ベースのポリシー", "ok", f"{allow[0].policy} の {allow[0].sid} が許可している"))

    # --- 段 6・7: 境界とセッションポリシー ---
    for layer, name, skip in (("境界", boundary, skip_boundary), ("セッションポリシー", session, skip_session)):
        if not name:
            steps.append(Step(layer, "skip", "付いていない"))
        elif skip:
            steps.append(Step(layer, "skip", "リソースベースのポリシーが直接許可したので、上限にならない"))
        elif any(h.effect == "Allow" for h in find_hits([name], req, load)):
            steps.append(Step(layer, "ok", f"{name} の範囲の中"))
        else:
            steps.append(Step(layer, "deny", f"{name} に、このアクションの許可がない"))
            return Decision(False, f"{layer}（{name}）の範囲の外", steps)

    return Decision(True, "必要な段の全部で許可された", steps)


# ----------------------------------------------------------------------
# 6. ファイルの読み込みと、書き方の検査
# ----------------------------------------------------------------------
def make_loader(policy_dir: Path = POLICY_DIR):
    files = {p.stem: p for p in sorted(policy_dir.rglob("*.json"))}

    def load(name: str) -> dict:
        if name in MANAGED:
            return MANAGED[name]
        path = files.get(name) or Path(name)
        if not path.is_file():
            raise FileNotFoundError(f"ポリシーが見つかりません: {name}")
        return json.loads(path.read_text(encoding="utf-8"))

    return load


def lint(policy: dict, kind: str) -> tuple[list[str], int]:
    """よくある書きまちがいを調べて、(問題の一覧, 空白を除いた文字数) を返す。"""
    problems = []
    size = len(json.dumps(policy, ensure_ascii=False, separators=(",", ":")))
    if kind in SIZE_LIMIT and size > SIZE_LIMIT[kind]:
        problems.append(f"文字数が上限（{SIZE_LIMIT[kind]:,} 文字）をこえている")
    if policy.get("Version") != "2012-10-17":
        problems.append('Version は "2012-10-17" と書く')
    for i, st in enumerate(as_list(policy.get("Statement", []))):
        name = st.get("Sid", f"{i + 1} 番目の文")
        if st.get("Effect") not in ("Allow", "Deny"):
            problems.append(f"{name}: Effect は Allow か Deny")
        if ("Action" in st) == ("NotAction" in st):
            problems.append(f"{name}: Action と NotAction は、どちらか 1 つだけを書く")
        for a in as_list(st.get("Action", [])) + as_list(st.get("NotAction", [])):
            if a != "*" and not re.fullmatch(r"[A-Za-z0-9-]+:[A-Za-z0-9*?]+", a):
                problems.append(f"{name}: アクションの書き方がおかしい（{a}）")
        if kind in ("scp", "identity") and ("Principal" in st or "NotPrincipal" in st):
            problems.append(f"{name}: この種類のポリシーに Principal は書けない")
        if kind == "rcp":
            if st.get("Effect") != "Deny":
                problems.append(f"{name}: 自分で作る RCP の Effect は Deny だけ")
            if st.get("Principal") != "*":
                problems.append(f'{name}: RCP の Principal は "*" だけ')
            if "NotAction" in st or "*" in as_list(st.get("Action", [])):
                problems.append(f'{name}: RCP の Action には、s3:* のようにサービス名を書く（"*" だけや NotAction は使えない）')
        if kind == "scp" and st.get("Effect") == "Deny":
            risky = [
                key
                for op, pairs in st.get("Condition", {}).items()
                if op.startswith(("StringNot", "ArnNot", "NotIp", "NumericNot"))
                for key in pairs
                if key.lower() not in ALWAYS_PRESENT
            ]
            if risky and "*" in as_list(st.get("Resource", [])) and "Action" in st:
                keys = "、".join(risky)
                problems.append(f"{name}: 注意。{keys} が付かない資源にも Deny が当たる。Resource を絞れるか考える")
        try:
            condition_match(st.get("Condition"), {})
        except UnsupportedPolicy as e:
            problems.append(f"{name}: この道具では判定できない条件がある（{e}）")
    return problems, size


# ----------------------------------------------------------------------
# 7. 画面への表示
# ----------------------------------------------------------------------
MARK = {"ok": "○", "deny": "×", "skip": "―"}
WORD = {True: "許可（Allow）", False: "拒否（Deny）"}


def show(sc: dict, d: Decision) -> None:
    pr = sc["principal"]
    who = pr.get("name") or pr.get("service") or "ルートユーザー"
    print(f"\n■ {sc['id']}：{sc['title']}")
    print(f"  だれが  ：{pr.get('account', 'AWS')} の {who}")
    print(f"  何を    ：{sc['action']}")
    print(f"  どれに  ：{sc['resource']}（持ち主：{sc.get('resourceAccount', pr.get('account'))}）")
    if sc.get("context"):
        print("  条件の値：" + "、".join(f"{k}={v}" for k, v in sc["context"].items()))
    print("  ----")
    for i, s in enumerate(d.steps, 1):
        print(f"  {i}. {MARK[s.result]} {s.layer}：{s.detail}")
    print("  ----")
    print(f"  結果：{WORD[d.allowed]}  理由：{d.reason}")


def print_tree(org: Organization) -> None:
    def walk(node: dict, depth: int) -> None:
        pad = "  " * depth
        print(f"{pad}[{node['name']}]")
        print(f"{pad}  SCP: {', '.join(node.get('scp', []))}")
        print(f"{pad}  RCP: {', '.join(node.get('rcp', DEFAULT_RCP))}")
        for a in node.get("accounts", []):
            star = "  ← SCP も RCP も効かない" if a == org.management else ""
            print(f"{pad}  ・{a}（{org.data['accounts'][a]['note']}）{star}")
        for c in node.get("children", []):
            walk(c, depth + 1)

    print(f"組織 {org.org_id}")
    walk(org.data["root"], 0)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="ポリシーの重なりを手元で試す（AWS には接続しない）")
    sub = p.add_subparsers(dest="cmd", required=True)
    org_file = argparse.ArgumentParser(add_help=False)
    org_file.add_argument("--org", type=Path, default=LAB_DIR / "organization.json", help="組織の形を書いたファイル")
    sub.add_parser("tree", help="組織の形を見る", parents=[org_file])
    sub.add_parser("list", help="練習問題の一覧")
    r = sub.add_parser("run", help="練習問題を判定する")
    r.add_argument("id", help="問題の番号（01〜18）か all")
    r.add_argument("--guess", choices=["allow", "deny"], help="自分の予想")
    c = sub.add_parser("check", help="自分で書いた問題を判定する", parents=[org_file])
    c.add_argument("file", type=Path)
    ln = sub.add_parser("lint", help="ポリシーの書き方を調べる")
    ln.add_argument("file", type=Path)
    ln.add_argument("--type", choices=["scp", "rcp", "identity"], required=True)
    args = p.parse_args(argv)

    org_path = getattr(args, "org", LAB_DIR / "organization.json")
    org_data = json.loads(org_path.read_text(encoding="utf-8"))
    load = make_loader()

    if args.cmd == "tree":
        print_tree(Organization(org_data))
        return 0

    if args.cmd == "lint":
        problems, size = lint(json.loads(args.file.read_text(encoding="utf-8")), args.type)
        limit = f" / 上限 {SIZE_LIMIT[args.type]:,}" if args.type in SIZE_LIMIT else ""
        print(f"{args.file.name}：空白を除いて {size:,} 文字{limit}")
        for x in problems:
            print(f"  ! {x}")
        print("  問題は見つかりませんでした" if not problems else f"  {len(problems)} 件を確かめてください")
        return 1 if problems else 0

    if args.cmd == "check":
        sc = json.loads(args.file.read_text(encoding="utf-8"))
        sc.setdefault("id", "自作")
        sc.setdefault("title", args.file.name)
        show(sc, evaluate(sc, Organization(org_data, sc.get("override")), load))
        return 0

    scenarios = json.loads((LAB_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
    if args.cmd == "list":
        group = None
        for sc in scenarios:
            if sc["group"] != group:
                group = sc["group"]
                print(f"\n◆ {group}")
            print(f"  {sc['id']}  {sc['title']}")
        print("\n次の一歩: python policy_lab.py run 01 --guess allow（または deny）")
        return 0

    chosen = scenarios if args.id == "all" else [s for s in scenarios if s["id"] == args.id.zfill(2)]
    if not chosen:
        print(f"問題 {args.id} はありません。python policy_lab.py list で番号を確かめてください。")
        return 2
    ng = 0
    for sc in chosen:
        d = evaluate(sc, Organization(org_data, sc.get("override")), load)
        same = d.allowed == (sc["expected"] == "allow")
        ng += not same
        if args.id == "all":
            print(f"{'OK' if same else 'NG'}  {sc['id']}  {WORD[d.allowed]}  {sc['title']}  … {d.reason}")
            continue
        print(f"\n【問題】{sc['story']}")
        show(sc, d)
        if args.guess:
            print("  予想：" + ("当たり！" if (args.guess == "allow") == d.allowed else "はずれ。どの段で止まったか（通ったか）を見直そう"))
        print(f"  ポイント：{sc['lesson']}")
    if args.id == "all":
        print(f"\n{len(chosen)} 問中 {len(chosen) - ng} 問が、想定した答えと同じでした")
    return 1 if ng else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except UnsupportedPolicy as err:
        print(f"判定できません：{err}")
        sys.exit(2)
