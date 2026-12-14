"""認可のルール（だれが、何をしてよいか）を 1 か所にまとめたもの。

どの関数も「ユーザー」と「データ」を受け取って True / False を返すだけで、AWS を呼ばない。
そのため、AWS がなくてもテストできる（tools/authz_demo.py）。

ルールの一覧
- ボードを見る・書き込む: そのボードのメンバー（運営者 moderators は、見るだけはできる）
- メンバーを招待する・外す: そのボードの admin
- 投稿を編集する: 投稿した本人だけ
- 投稿を削除する: 投稿した本人か、運営者（moderators グループ）
- タスクを更新する: タスクを作った人・担当者・ボードの admin
- 全ボードの一覧: 運営者だけ
"""


def is_member(member) -> bool:
    return member is not None


def is_board_admin(member) -> bool:
    return member is not None and member.get("role") == "admin"


def can_read_board(user, member) -> bool:
    return is_member(member) or user.is_moderator


def can_write_board(user, member) -> bool:
    # 投稿・コメント・タスクの作成はメンバーだけ（運営者でも、メンバーでなければ書けない）
    return is_member(member)


def can_manage_members(user, member) -> bool:
    return is_board_admin(member)


def can_remove_member(user, member, board, target_user_id) -> bool:
    if target_user_id == board.get("ownerId"):
        return False  # ボードを作った人は外せない
    if target_user_id == user.user_id and is_member(member):
        return True  # 自分で抜けるのは OK
    return is_board_admin(member)


def can_edit_post(user, post) -> bool:
    return post is not None and post.get("authorId") == user.user_id


def can_delete_post(user, post) -> bool:
    return post is not None and (post.get("authorId") == user.user_id or user.is_moderator)


def can_update_task(user, member, task) -> bool:
    if task is None or not is_member(member):
        return False
    return (
        task.get("createdBy") == user.user_id
        or task.get("assigneeId") == user.user_id
        or is_board_admin(member)
    )


def can_list_all_boards(user) -> bool:
    return user.is_moderator
