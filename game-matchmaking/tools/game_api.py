"""プレイヤーのサインアップ・サインイン（Cognito）と、ゲームの API（API Gateway）を呼ぶ部分。

play.py と bots.py から使う。標準ライブラリ（urllib）と boto3 だけで書いている。
"""

import json
import secrets
import time
import urllib.error
import urllib.request
from pathlib import Path

import boto3
from botocore import UNSIGNED
from botocore.config import Config

from stack_outputs import REGION, get_outputs

# プレイヤーごとのパスワードとトークンの保存先（.gitignore 済み。他人に渡さない）
PLAYERS_DIR = Path(__file__).parent / ".players"

# サインアップ・サインインは「だれでも呼べる」API なので、AWS の認証情報で署名しない
cognito = boto3.client("cognito-idp", region_name=REGION, config=Config(signature_version=UNSIGNED))


class ApiError(Exception):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}: {body}")
        self.status = status
        self.body = body


def _profile_path(name):
    return PLAYERS_DIR / f"{name}.json"


def signup(name):
    """プレイヤーを登録する。パスワードは自動で作り、.players/<name>.json に保存する"""
    path = _profile_path(name)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    password = secrets.token_urlsafe(18)  # 推測されにくいランダムなパスワード
    cognito.sign_up(ClientId=get_outputs()["UserPoolClientId"], Username=name, Password=password)
    PLAYERS_DIR.mkdir(exist_ok=True)
    profile = {"name": name, "password": password}
    path.write_text(json.dumps(profile), encoding="utf-8")
    return profile


def id_token(name):
    """サインインして ID トークン（JWT）を返す。期限内なら保存したものを使い回す"""
    path = _profile_path(name)
    if not path.exists():
        raise SystemExit(f"プレイヤー {name} が未登録です。先に python play.py signup {name} を実行してください")
    profile = json.loads(path.read_text(encoding="utf-8"))
    if profile.get("idToken") and profile.get("expiresAt", 0) > time.time() + 60:
        return profile["idToken"]
    res = cognito.initiate_auth(
        ClientId=get_outputs()["UserPoolClientId"],
        AuthFlow="USER_PASSWORD_AUTH",
        AuthParameters={"USERNAME": name, "PASSWORD": profile["password"]},
    )["AuthenticationResult"]
    profile["idToken"] = res["IdToken"]
    profile["expiresAt"] = time.time() + res["ExpiresIn"]
    path.write_text(json.dumps(profile), encoding="utf-8")
    return profile["idToken"]


def call(method, path, token=None, body=None, query=""):
    """ゲームの API を呼んで、JSON を返す"""
    url = get_outputs()["ApiUrl"].rstrip("/") + path + (f"?{query}" if query else "")
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("content-type", "application/json")
    if token:
        req.add_header("authorization", f"Bearer {token}")  # Cognito の ID トークン
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raise ApiError(err.code, err.read().decode("utf-8", "replace")) from None


def wait_for_match(name, on_update=None, interval=2.0):
    """マッチングを始め、成立・失敗するまで待つ。最後のチケットの情報を返す"""
    token = id_token(name)
    started = time.time()
    ticket = call("POST", "/match", token)
    ticket_id = ticket["ticketId"]
    last = None
    while True:
        try:
            time.sleep(interval)
        except KeyboardInterrupt:
            # Ctrl+C で止めたら、チケットを取り消してから終わる（StopMatchmaking）
            try:
                call("DELETE", f"/match/{ticket_id}", token)
                print("マッチングを取り消しました")
            except ApiError as err:
                print(f"取り消せませんでした（すでに成立・終了している可能性があります）: {err}")
            raise
        ticket = call("GET", f"/match/{ticket_id}", token)
        status = ticket.get("status")
        if on_update and status != last:
            on_update(status, ticket, time.time() - started)
        last = status
        if status in ("COMPLETED", "TIMED_OUT", "CANCELLED", "FAILED"):
            ticket["waitedSeconds"] = round(time.time() - started, 1)
            return ticket
