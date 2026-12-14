"""トークンのクレームから「だれが呼んだか」を取り出す。

トークンの署名・有効期限・発行者・クライアント ID のチェックは、
API Gateway の JWT オーソライザーが済ませている。ここに届くのは「本物のトークン」だけ。
ただし「その人が何をしてよいか（認可）」は、ここから先の Lambda のコードで決める。
"""
import os
from dataclasses import dataclass, field

from util import ApiError

MODERATOR_GROUP = os.environ.get("MODERATOR_GROUP", "moderators")


@dataclass
class User:
    user_id: str  # Cognito の sub（ユーザーごとに一意で、変わらない ID）
    username: str
    groups: list = field(default_factory=list)

    @property
    def is_moderator(self) -> bool:
        return MODERATOR_GROUP in self.groups


def parse_groups(raw) -> list:
    """cognito:groups クレームを list にする。

    HTTP API の JWT オーソライザーは、配列のクレームを "[moderators editors]" のような
    文字列にして Lambda に渡すことがある。list でも文字列でも受け取れるようにしておく。
    """
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(g) for g in raw]
    text = str(raw).strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    return [g for g in text.replace(",", " ").split() if g]


def current_user(event) -> User:
    claims = (
        event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    )
    sub = claims.get("sub")
    if not sub:
        # オーソライザーを付け忘れたルートなど。本人が分からないときは、何もさせない
        raise ApiError(401, "unauthorized")
    # アクセストークンなら username、ID トークンなら cognito:username に入っている
    username = claims.get("username") or claims.get("cognito:username") or sub
    return User(user_id=sub, username=username, groups=parse_groups(claims.get("cognito:groups")))
