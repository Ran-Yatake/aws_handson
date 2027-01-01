"""だれの頼みごとかを、認証情報（トークン）から決める。

★ 利用者の情報は、道具の引数にしません。モデルが自由に書ける場所に置くと、
   「staff-b さんとして取り消して」という頼みごとで、他人になりすませるからです。
"""
import base64
import hashlib
import json
from dataclasses import dataclass, field

from .settings import ADMIN_GROUP


@dataclass(frozen=True)
class User:
    sub: str  # 変わらない ID（Cognito の sub）
    name: str = ""  # 画面に出すユーザー名
    groups: tuple = field(default_factory=tuple)

    @property
    def is_admin(self) -> bool:
        return ADMIN_GROUP in self.groups

    @property
    def approver_keys(self) -> list:
        """この人が承認できるものの「宛先」"""
        return [f"USER#{self.sub}"] + [f"GROUP#{g}" for g in self.groups]

    @property
    def log_id(self) -> str:
        """記録に残す、利用者の代わりの ID（名前や sub をそのまま書かない）"""
        return hashlib.sha256(self.sub.encode()).hexdigest()[:12]


class AuthError(Exception):
    pass


def _groups(value) -> tuple:
    # HTTP API の JWT オーソライザーは、配列の値を "[soumu staff]" という文字列で渡してくる
    if isinstance(value, str):
        value = value.strip("[]").replace(",", " ").split()
    return tuple(value or ())


def user_from_claims(claims: dict) -> User:
    if not claims.get("sub"):
        raise AuthError("トークンに sub がありません")
    return User(
        sub=str(claims["sub"]),
        name=str(claims.get("username") or claims.get("cognito:username") or ""),
        groups=_groups(claims.get("cognito:groups")),
    )


def user_from_bearer(header: str) -> User:
    """Authorization ヘッダーのトークンの中身を読む。

    署名の検証はしていません。AgentCore Runtime が、コードに届ける前に検証しているからです。
    Runtime の外（検証する入口がない場所）で、この関数を使ってはいけません。
    """
    try:
        token = header.removeprefix("Bearer ").strip()
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (AttributeError, IndexError, ValueError) as e:
        raise AuthError("トークンを読めません") from e
    return user_from_claims(claims)
