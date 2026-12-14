# 05 自動で直そう（Lambda）

[← 04 設定ミスを検知](04-detect-config.md) ｜ [目次](../README.md) ｜ [次へ：06 脅威を検知 →](06-detect-threats.md)

## この章のゴール

- 自動修復の **5 つの安全装置** と、IAM による二重の制限を説明できる
- **DRY_RUN** を外して自動修復を有効にし、SG と S3 の設定ミスが **自動で直る** ことを確かめた
- **冪等性**（何度実行しても同じ結果になる）と **重複の排除** を、テストイベントで確かめた
- 教材のタグがないリソースは **直さずに通知だけ** になることを確かめた

---

## 1. 自動修復の安全装置

![自動修復の安全装置](../images/safety-guards.svg)

`lambda/remediate/app.py` を開きます。`handler` は、次の関門を順に通ったときだけ直します。

| # | 関門 | コード | 通れなかったら |
|---|---|---|---|
| 1 | **同じイベントを 2 回処理しない** | `first_time(event["id"])` | 何もしない（`duplicate`） |
| 2 | **直してよいルールか** | `if rule not in FIXERS` | 通知だけ（`NOTIFY_ONLY`） |
| 3 | **教材のタグ付きか** | `if not is_owned(tags)` | 通知だけ（`NOTIFY_ONLY`） |
| 4 | **まだ壊れているか** | `world_ssh_rule_ids()` が空なら | 何もしない（`SKIPPED`） |
| 5 | **DRY_RUN でないか** | `if dry_run()` | 記録と通知だけ（`DRY_RUN`） |

```python
# ルール名 → （リソースのタグを読む関数, 直す関数）。ここに無いルールは「通知だけ」
FIXERS = {
    RULE_SSH: (sg_tags, fix_security_group),
    RULE_S3_BPA: (bucket_tags, fix_bucket),
}
```

**自動で直すものを一覧（許可リスト）で明示** している点が大切です。「直さないものを並べる（拒否リスト）」方式だと、新しいルールを足したとき、うっかり自動修復の対象になってしまいます。

### 1.1 直し方は「必要な分だけ」

SG の修復は、SG を消したり、ルールを全部消したりはしません。

```python
def world_ssh_rule_ids(group_id: str) -> list[str]:
    """インターネット全体から 22 番に入れる「受信」ルールの ID を探す。"""
    ...
        if r.get("CidrIpv4") != WORLD_V4 and r.get("CidrIpv6") != WORLD_V6:
            continue
        ...
        if proto == "-1" or (proto == "tcp" and lo <= SSH <= hi):
            found.append(r["SecurityGroupRuleId"])
```

`0.0.0.0/0`（IPv4）か `::/0`（IPv6）から 22 番に入れるルール **だけ** を、ルールの ID で消します。社内のネットワーク（例：`10.0.0.0/8`）からの SSH のルールは残ります。

### 1.2 IAM による二重の制限

03 章の ⑪ のとおり、Lambda のロールは、

- `ec2:RevokeSecurityGroupIngress` は **`aws:ResourceTag/Project = security-auto-remediation` の SG だけ**
- `s3:PutBucketPublicAccessBlock` は **練習用のバケットだけ**

に限定されています。コードの関門 3 をすり抜けるバグがあっても、IAM が止めます（**多層防御**）。

### 1.3 冪等性と重複の排除

- **冪等性**：直す前に今の状態を調べ、**すでに直っていれば何もしない**（`SKIPPED`）。何度実行しても、結果は「直っている」状態 1 つです。
- **重複の排除**：EventBridge は、失敗したときなどに **同じイベントを再送** することがあります（この教材では最大 2 回の再試行）。`lambda/shared/common.py` の `first_time()` が、DynamoDB の **条件付き書き込み**（まだ無いときだけ書く）でイベント ID を記録し、2 回目以降を見分けます。

```python
table().put_item(
    Item={"pk": f"EVENT#{event_id}", "sk": "-", "expiresAt": int(time.time()) + ttl_hours * 3600},
    ConditionExpression="attribute_not_exists(pk)",
)
```

> [!NOTE]
> 冪等性と重複の排除は、似ていますが別のものです。冪等性は「**何度やっても結果が同じ**」、重複の排除は「**同じ依頼を 2 回やらない**」です。重複の排除だけだと、別のイベント（例：Config の再評価）で同じものを直しに来たとき、直す処理をもう一度実行してしまいます。両方そろえるのが安全です。

## 2. テストイベントで安全装置を確かめる（DRY_RUN のまま）

まだ `dryRun: true` のまま、Lambda のコンソールで安全装置を確かめます。

1. コンソールの **Lambda** → 関数 `security-auto-remediation-remediate` → **テスト** タブを開きます。
2. **新しいイベントを作成** を選び、名前を `not-owned` にして、次の JSON を貼り付けます。`sg-xxxxxxxx` は、**教材以外の SG**（たとえば、デフォルトの VPC の `default` SG）の ID に書き換えます。

```json
{
  "id": "test-not-owned-1",
  "source": "aws.config",
  "detail-type": "Config Rules Compliance Change",
  "detail": {
    "configRuleName": "security-auto-remediation-restricted-ssh",
    "resourceType": "AWS::EC2::SecurityGroup",
    "resourceId": "sg-xxxxxxxx",
    "newEvaluationResult": { "complianceType": "NON_COMPLIANT" }
  }
}
```

3. **テスト** を押します。結果は次のようになります。

```json
{ "action": "NOTIFY_ONLY", "note": "教材のタグが付いていないため、自動では直しません" }
```

4. もう一度 **テスト** を押します（同じ `id`）。今度は重複として扱われます。

```json
{ "skipped": "duplicate" }
```

> [!CAUTION]
> テストイベントの `resourceId` に、教材以外の SG を指定しても、この Lambda は **タグの確認で止まり**、さらに **IAM でも変更できない** ので、その SG は変わりません。ただし、**ほかの人のアカウントや本番のアカウントで試さないでください**。

## 3. 自動修復を有効にする（DRY_RUN を外す）

`infra/cdk.json` の `dryRun` を `false` にします。

```json
"dryRun": false,
```

`infra` フォルダで、もう一度デプロイします（Lambda の環境変数が変わるだけなので、1〜2 分で終わります）。

```bash
npx cdk deploy --all
```

```text
SecurityAutoRemediationStack.DryRun = false
```

## 4. 設定ミスを作り直して、自動で直るのを見る

04 章の設定ミスは、まだ **違反のまま** です。Config は「結果が **変わった** とき」にしかイベントを送らないので、このまま待っても自動修復は動きません。いったん元に戻してから、もう一度壊します。

1. `tools` フォルダで、練習の残りを片付けます（IAM の鍵とポリシーも消えます）。

```bash
python cleanup.py --yes
```

```text
実行: IAM: security-auto-remediation-practice-user のアクセスキー AKIAXXXX… を削除
実行: IAM: security-auto-remediation-practice-user のインラインポリシー drill-deny-all を削除
実行: SG: sg-0123456789abcdef0 のインターネット全体からの受信ルール 1 個を削除
実行: S3: securityautoremediation…practicebucket… のパブリックアクセスブロックを有効に戻す
```

2. `status.py --watch` で、ルールが **すべて「準拠」** に戻るまで待ちます（数分）。
3. もう一度、SSH と S3 の設定ミスを作ります。

```bash
python break.py ssh
python break.py s3
```

4. 数分待つと、`status.py --watch` の表示が次のように変わります。

```text
  restricted-ssh                    ★違反    →（しばらくして）準拠
  セキュリティグループ              ★開いている → 閉じている
  S3 パブリックアクセスブロック     ★外れている → 有効
```

5. メールも届きます。

```text
件名: [AUTO_FIXED] config restricted-ssh: sg-0123456789abcdef0

【自動で修復しました】

Config のルール: security-auto-remediation-restricted-ssh
リソース: AWS::EC2::SecurityGroup / sg-0123456789abcdef0
結果: 0.0.0.0/0 から 22 番へのルール 1 個を削除しました
DRY_RUN: いいえ
```

6. 監査ログを見ます。

```bash
python audit.py
```

```text
12/14 11:12:40 remediation  自動修復   MEDIUM   securityautoremediati… バケットのパブリックアクセスブロックを 4 つとも有効にしました
12/14 11:11:58 remediation  自動修復   HIGH     sg-0123456789abcdef0      0.0.0.0/0 から 22 番へのルール 1 個を削除しました
```

> [!TIP]
> 自動修復が動くと、Config がその変更を記録して再評価し、ルールは「準拠」に戻ります。この「準拠に戻った」イベントは、EventBridge のルール (a) のパターン（`NON_COMPLIANT` だけ）に当てはまらないので、Lambda は呼ばれません。

## 5. 冪等性を確かめる

Lambda のコンソールのテストで、**練習用の SG の ID**（`status.py` に表示される `sg-…`）と、**新しい `id`** を使って実行します。

```json
{
  "id": "test-idempotent-1",
  "source": "aws.config",
  "detail-type": "Config Rules Compliance Change",
  "detail": {
    "configRuleName": "security-auto-remediation-restricted-ssh",
    "resourceType": "AWS::EC2::SecurityGroup",
    "resourceId": "sg-0123456789abcdef0",
    "newEvaluationResult": { "complianceType": "NON_COMPLIANT" }
  }
}
```

```json
{ "action": "SKIPPED", "note": "すでに直っていました（0.0.0.0/0 の 22 番のルールなし）" }
```

すでに直っているので、何もしません。

## 6. 自動修復の記録と通知

自動修復は、**黙って直してはいけません**。直したことを人が知らないと、

- 「開けたはずのポートが、いつの間にか閉じている」と、ほかの担当者が混乱する
- 同じ設定ミスが何度も起きていることに気づけない（**根本原因** が直らない）

からです。この教材では、直した・直さなかった・失敗した、のすべてを **監査ログ** に残し、**メール** で知らせています。

> [!WARNING]
> **学習用の簡略化**：この教材の自動修復は、**直してよいかどうかを Lambda のコードの一覧で決めて** います。本番では、例外（「このバケットは公開してよい」など）をタグや設定ファイルで管理し、**変更の承認の手続き** を経てから自動修復の対象を増やします。また、AWS Config には **SSM Automation のランブックで直す「修復アクション」** の機能もあります（09 章）。

---

## ✅ チェックリスト

- [ ] 5 つの安全装置と、IAM による二重の制限を説明できる
- [ ] テストイベントで、タグのない SG が `NOTIFY_ONLY`、2 回目が `duplicate` になった
- [ ] `dryRun: false` でデプロイし、SG と S3 が自動で直った
- [ ] `[AUTO_FIXED]` のメールが届き、監査ログに「自動修復」が記録された
- [ ] 直ったあとのテストで `SKIPPED`（冪等性）になった

## 💡 考えてみよう

- break.py で SSH を開け、自動修復が閉じ、また break.py で開け…を、人ではなく **別の自動化**（例：古い CloudFormation のテンプレート）がくり返していたら、何が起きるでしょうか。どう気づき、どう直すべきでしょうか。
- 自動修復の Lambda そのものが乗っ取られたら、何ができてしまうでしょうか。この教材の設計は、その被害をどう小さくしていますか。

<details>
<summary>解答例</summary>

- 「開ける → 閉じる」が延々とくり返され、通知が大量に届きます（**修復のループ**）。監査ログで、同じリソースの `AUTO_FIXED` が短い間隔で何度も記録されていれば、ループの合図です。直すべきなのは自動修復ではなく、**開けている元**（テンプレートやスクリプト）です。対策として、「同じリソースを 1 時間に 3 回以上直したら、自動修復をやめて人に知らせる」といった **回数の上限** を自動修復に入れることもあります。
- この教材の remediate のロールは、**教材のタグ付きの SG のルールを消す** ことと、**練習用のバケットのブロックを有効にする** ことしかできません（読み取りの権限を除く）。ルールを **追加** したり、ブロックを **外したり**、ほかのバケットを変えたりはできないので、乗っ取られても「守る方向の変更」しかできません。**自動修復のロールには、直すための最小限の権限だけを与える**（最小権限の原則）ことで、被害を小さくしています。

</details>

[← 04 設定ミスを検知](04-detect-config.md) ｜ [目次](../README.md) ｜ [次へ：06 脅威を検知 →](06-detect-threats.md)
