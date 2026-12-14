"""DynamoDB の読み書き（シングルテーブル設計）。

| データ       | PK            | SK                          | GSI1PK          | GSI1SK                  |
|--------------|---------------|-----------------------------|-----------------|-------------------------|
| プロフィール | USER#<sub>    | PROFILE                     | EMAIL#<email>   | PROFILE                 |
| ボード       | BOARD#<id>    | META                        | BOARDS          | <作成日時>#<id>         |
| メンバー     | BOARD#<id>    | MEMBER#<sub>                | USER#<sub>      | BOARD#<id>              |
| 投稿         | BOARD#<id>    | POST#<postId>               | ―               | ―                       |
| コメント     | BOARD#<id>    | COMMENT#<postId>#<id>       | ―               | ―                       |
| タスク       | BOARD#<id>    | TASK#<taskId>               | USER#<担当者>   | TASK#<期限>#<taskId>    |
（タスクの GSI1 は担当者がいるときだけ付ける＝スパースインデックス）
"""
import os

import boto3
from boto3.dynamodb.conditions import Attr, Key
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError

_dynamodb = boto3.resource("dynamodb")
TABLE_NAME = os.environ.get("TABLE_NAME", "serverless-auth-app-main")
table = _dynamodb.Table(TABLE_NAME)
client = _dynamodb.meta.client
_serializer = TypeSerializer()

NO_DUE = "9999-12-31"  # 期限なしのタスクは、期限順で最後に並べる


class ConditionFailed(Exception):
    """条件付き書き込みの条件を満たさなかった（作成者でない・版が古い・すでにある など）。"""


def _clean(item):
    """キーの属性（PK・SK・GSI1…）を取り除いて、画面に返す形にする。"""
    if item is None:
        return None
    return {k: v for k, v in item.items() if k not in ("PK", "SK", "GSI1PK", "GSI1SK")}


def _query_all(**kwargs):
    items = []
    while True:
        res = table.query(**kwargs)
        items.extend(res.get("Items", []))
        if "LastEvaluatedKey" not in res:
            return items
        kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]


def _is_condition_failed(err: ClientError) -> bool:
    code = err.response["Error"]["Code"]
    return code in ("ConditionalCheckFailedException", "TransactionCanceledException")


# ---------- プロフィール ----------
def get_profile(user_id):
    # AP1: 自分のプロフィール
    return _clean(table.get_item(Key={"PK": f"USER#{user_id}", "SK": "PROFILE"}).get("Item"))


def find_profile_by_email(email):
    # AP2: メールアドレスからユーザーを探す（GSI1）
    res = table.query(
        IndexName="GSI1",
        KeyConditionExpression=Key("GSI1PK").eq(f"EMAIL#{email.strip().lower()}") & Key("GSI1SK").eq("PROFILE"),
    )
    items = res.get("Items", [])
    return _clean(items[0]) if items else None


# ---------- ボードとメンバー ----------
def get_board(board_id):
    # AP4: ボードの情報
    return _clean(table.get_item(Key={"PK": f"BOARD#{board_id}", "SK": "META"}).get("Item"))


def get_member(board_id, user_id):
    # AP6: このユーザーはこのボードのメンバーか（認可のチェックで毎回使う）
    return _clean(table.get_item(Key={"PK": f"BOARD#{board_id}", "SK": f"MEMBER#{user_id}"}).get("Item"))


def _member_item(board, profile, role, now):
    return {
        "PK": f"BOARD#{board['boardId']}",
        "SK": f"MEMBER#{profile['userId']}",
        "type": "member",
        "boardId": board["boardId"],
        "boardName": board["name"],  # 「自分のボード一覧」で名前を出すために、ここにも持たせる（非正規化）
        "userId": profile["userId"],
        "email": profile.get("email", ""),
        "displayName": profile.get("displayName", ""),
        "role": role,
        "joinedAt": now,
        "GSI1PK": f"USER#{profile['userId']}",
        "GSI1SK": f"BOARD#{board['boardId']}",
    }


def _to_ddb(item):
    return {k: _serializer.serialize(v) for k, v in item.items()}


def create_board(board, owner_profile, now):
    """ボードと「作った人を admin にするメンバー」を、トランザクションでまとめて書く。"""
    meta = {
        "PK": f"BOARD#{board['boardId']}",
        "SK": "META",
        "type": "board",
        **board,
        "GSI1PK": "BOARDS",
        "GSI1SK": f"{now}#{board['boardId']}",
    }
    member = _member_item(board, owner_profile, "admin", now)
    client.transact_write_items(
        TransactItems=[
            {"Put": {"TableName": TABLE_NAME, "Item": _to_ddb(meta), "ConditionExpression": "attribute_not_exists(PK)"}},
            {"Put": {"TableName": TABLE_NAME, "Item": _to_ddb(member), "ConditionExpression": "attribute_not_exists(PK)"}},
        ]
    )


def add_member(board, profile, role, now):
    try:
        # すでにメンバーなら書かない（条件付き書き込み）
        table.put_item(Item=_member_item(board, profile, role, now), ConditionExpression="attribute_not_exists(PK)")
    except ClientError as err:
        if _is_condition_failed(err):
            raise ConditionFailed("already a member")
        raise


def remove_member(board_id, user_id):
    table.delete_item(Key={"PK": f"BOARD#{board_id}", "SK": f"MEMBER#{user_id}"})


def list_members(board_id):
    # AP5: ボードのメンバー一覧
    items = _query_all(KeyConditionExpression=Key("PK").eq(f"BOARD#{board_id}") & Key("SK").begins_with("MEMBER#"))
    return [_clean(i) for i in items]


def list_my_boards(user_id):
    # AP3: 自分が参加しているボード（GSI1。メンバーの項目に GSI1PK=USER#<sub> を付けてある）
    items = _query_all(
        IndexName="GSI1",
        KeyConditionExpression=Key("GSI1PK").eq(f"USER#{user_id}") & Key("GSI1SK").begins_with("BOARD#"),
    )
    return [{"boardId": i["boardId"], "name": i.get("boardName", ""), "role": i.get("role")} for i in items]


def list_all_boards():
    # AP11: 全ボード（運営者だけ。GSI1PK=BOARDS に集めてある）
    items = _query_all(IndexName="GSI1", KeyConditionExpression=Key("GSI1PK").eq("BOARDS"), ScanIndexForward=False)
    return [_clean(i) for i in items]


# ---------- 投稿とコメント ----------
def list_posts(board_id, limit=50):
    # AP7: 新しい順（SK の POST#<時刻順の ID> を逆順に読む）
    res = table.query(
        KeyConditionExpression=Key("PK").eq(f"BOARD#{board_id}") & Key("SK").begins_with("POST#"),
        ScanIndexForward=False,
        Limit=limit,
    )
    return [_clean(i) for i in res.get("Items", [])]


def get_post(board_id, post_id):
    return _clean(table.get_item(Key={"PK": f"BOARD#{board_id}", "SK": f"POST#{post_id}"}).get("Item"))


def put_post(post):
    table.put_item(Item={"PK": f"BOARD#{post['boardId']}", "SK": f"POST#{post['postId']}", "type": "post", **post})


def update_post_by_author(board_id, post_id, author_id, title, body, now):
    """作成者本人のときだけ更新する。条件はデータベースが判定するので、読んでから書く間の割り込みにも強い。"""
    try:
        res = table.update_item(
            Key={"PK": f"BOARD#{board_id}", "SK": f"POST#{post_id}"},
            # title・body などは DynamoDB の予約語とぶつかることがあるので、#名前 で書く
            UpdateExpression="SET #title = :t, #body = :b, #updatedAt = :u",
            ConditionExpression=Attr("PK").exists() & Attr("authorId").eq(author_id),
            ExpressionAttributeNames={"#title": "title", "#body": "body", "#updatedAt": "updatedAt"},
            ExpressionAttributeValues={":t": title, ":b": body, ":u": now},
            ReturnValues="ALL_NEW",
        )
        return _clean(res["Attributes"])
    except ClientError as err:
        if _is_condition_failed(err):
            raise ConditionFailed("not the author")
        raise


def delete_post(board_id, post_id, author_id=None):
    """author_id を渡したときは「作成者本人なら」削除する。コメントも一緒に消す。"""
    condition = Attr("authorId").eq(author_id) if author_id is not None else Attr("PK").exists()
    try:
        table.delete_item(Key={"PK": f"BOARD#{board_id}", "SK": f"POST#{post_id}"}, ConditionExpression=condition)
    except ClientError as err:
        if _is_condition_failed(err):
            raise ConditionFailed("not the author")
        raise
    comments = _query_all(
        KeyConditionExpression=Key("PK").eq(f"BOARD#{board_id}") & Key("SK").begins_with(f"COMMENT#{post_id}#"),
        ProjectionExpression="PK, SK",
    )
    with table.batch_writer() as batch:
        for c in comments:
            batch.delete_item(Key={"PK": c["PK"], "SK": c["SK"]})


def list_comments(board_id, post_id):
    # AP8: 投稿のコメント（古い順）
    items = _query_all(
        KeyConditionExpression=Key("PK").eq(f"BOARD#{board_id}") & Key("SK").begins_with(f"COMMENT#{post_id}#")
    )
    return [_clean(i) for i in items]


def put_comment(comment):
    table.put_item(
        Item={
            "PK": f"BOARD#{comment['boardId']}",
            "SK": f"COMMENT#{comment['postId']}#{comment['commentId']}",
            "type": "comment",
            **comment,
        }
    )


# ---------- タスク ----------
def _task_gsi(task):
    if task.get("assigneeId"):
        return {"GSI1PK": f"USER#{task['assigneeId']}", "GSI1SK": f"TASK#{task.get('due') or NO_DUE}#{task['taskId']}"}
    return {}


def list_tasks(board_id):
    # AP9: ボードのタスク
    items = _query_all(KeyConditionExpression=Key("PK").eq(f"BOARD#{board_id}") & Key("SK").begins_with("TASK#"))
    return [_clean(i) for i in items]


def get_task(board_id, task_id):
    return _clean(table.get_item(Key={"PK": f"BOARD#{board_id}", "SK": f"TASK#{task_id}"}).get("Item"))


def put_task(task):
    table.put_item(
        Item={"PK": f"BOARD#{task['boardId']}", "SK": f"TASK#{task['taskId']}", "type": "task", **task, **_task_gsi(task)}
    )


def update_task_with_version(task, expected_version):
    """楽観的ロック: 読んだときの version と同じときだけ書き、version を 1 増やす。"""
    gsi = _task_gsi(task)
    values = {
        ":title": task["title"],
        ":status": task["status"],
        ":due": task.get("due") or "",
        ":aid": task.get("assigneeId") or "",
        ":aname": task.get("assigneeName") or "",
        ":u": task["updatedAt"],
        ":expected": expected_version,
        ":one": 1,
    }
    set_parts = [
        "#title = :title",
        "#s = :status",
        "#due = :due",
        "assigneeId = :aid",
        "assigneeName = :aname",
        "updatedAt = :u",
        "#v = #v + :one",
    ]
    if gsi:
        set_parts += ["GSI1PK = :g1pk", "GSI1SK = :g1sk"]
        values[":g1pk"] = gsi["GSI1PK"]
        values[":g1sk"] = gsi["GSI1SK"]
        update = "SET " + ", ".join(set_parts)
    else:
        update = "SET " + ", ".join(set_parts) + " REMOVE GSI1PK, GSI1SK"  # 担当者なし → インデックスから外す
    try:
        res = table.update_item(
            Key={"PK": f"BOARD#{task['boardId']}", "SK": f"TASK#{task['taskId']}"},
            UpdateExpression=update,
            ConditionExpression="#v = :expected",
            # status・version などは予約語とぶつかるので、#名前 で書く
            ExpressionAttributeNames={"#title": "title", "#s": "status", "#due": "due", "#v": "version"},
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )
        return _clean(res["Attributes"])
    except ClientError as err:
        if _is_condition_failed(err):
            raise ConditionFailed("version mismatch")
        raise


def list_my_tasks(user_id):
    # AP10: 自分が担当のタスク（期限の近い順）。GSI1 の SK が TASK#<期限>#… なので、そのまま期限順になる
    items = _query_all(
        IndexName="GSI1",
        KeyConditionExpression=Key("GSI1PK").eq(f"USER#{user_id}") & Key("GSI1SK").begins_with("TASK#"),
    )
    return [_clean(i) for i in items]
