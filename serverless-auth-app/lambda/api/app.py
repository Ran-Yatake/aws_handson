"""掲示板 + タスク管理の API（API Gateway HTTP API → この Lambda）。

1. API Gateway の JWT オーソライザーが、トークンが本物かを確かめる（認証）
2. auth.current_user() で、クレームから「だれか」を取り出す
3. policy.py のルールで「その人がそれをしてよいか」を確かめる（認可）← ここを忘れないこと
4. repo.py で DynamoDB を読み書きする
"""
import traceback

import policy
import repo
from auth import current_user
from util import ApiError, check_id, new_id, now_iso, parse_body, require_text, response, DATE_RE

TASK_STATUSES = ("todo", "doing", "done")


# ---------- 共通のチェック ----------
def load_board_for_read(user, board_id):
    """ボードを読む前のチェック。メンバー（または運営者）でなければ 403。"""
    member = repo.get_member(board_id, user.user_id)
    if not policy.can_read_board(user, member):
        raise ApiError(403, "you are not a member of this board")
    board = repo.get_board(board_id)
    if board is None:
        raise ApiError(404, "board not found")
    return board, member


def require_writer(user, board_id):
    member = repo.get_member(board_id, user.user_id)
    if not policy.can_write_board(user, member):
        raise ApiError(403, "you are not a member of this board")
    return member


def my_profile(user):
    profile = repo.get_profile(user.user_id)
    if profile is None:
        # 確認後トリガーより前に作られたユーザーなど。最低限の情報で続ける
        profile = {"userId": user.user_id, "email": "", "displayName": user.username[:8]}
    return profile


# ---------- ハンドラー ----------
def get_me(user, event):
    profile = my_profile(user)
    return 200, {**profile, "groups": user.groups, "isModerator": user.is_moderator}


def list_boards(user, event):
    return 200, {"boards": repo.list_my_boards(user.user_id)}


def create_board(user, event):
    data = parse_body(event)
    name = require_text(data, "name", 50)
    description = require_text(data, "description", 200, required=False)
    now = now_iso()
    board = {
        "boardId": new_id(),
        "name": name,
        "description": description,
        "ownerId": user.user_id,  # 作った人はトークンから決める（リクエストの本文は信じない）
        "createdAt": now,
    }
    repo.create_board(board, my_profile(user), now)
    return 201, board


def get_board(user, event, board_id):
    board, member = load_board_for_read(user, board_id)
    return 200, {"board": board, "myRole": member.get("role") if member else None, "members": repo.list_members(board_id)}


def invite_member(user, event, board_id):
    member = repo.get_member(board_id, user.user_id)
    if not policy.can_manage_members(user, member):
        raise ApiError(403, "only board admins can invite members")
    data = parse_body(event)
    email = require_text(data, "email", 254).lower()
    role = data.get("role", "member")
    if role not in ("admin", "member"):
        raise ApiError(400, "role must be admin or member")
    profile = repo.find_profile_by_email(email)
    if profile is None:
        # 先にサインアップしてもらう必要がある
        raise ApiError(404, "no user with this email (ask them to sign up first)")
    board = repo.get_board(board_id)
    try:
        repo.add_member(board, profile, role, now_iso())
    except repo.ConditionFailed:
        raise ApiError(409, "already a member")
    return 201, {"userId": profile["userId"], "email": profile.get("email"), "role": role}


def remove_member(user, event, board_id, target_id):
    member = repo.get_member(board_id, user.user_id)
    board = repo.get_board(board_id)
    if board is None or not policy.can_remove_member(user, member, board, target_id):
        raise ApiError(403, "you cannot remove this member")
    repo.remove_member(board_id, target_id)
    return 200, {"removed": target_id}


def list_posts(user, event, board_id):
    load_board_for_read(user, board_id)
    return 200, {"posts": repo.list_posts(board_id)}


def create_post(user, event, board_id):
    require_writer(user, board_id)
    data = parse_body(event)
    profile = my_profile(user)
    post = {
        "boardId": board_id,
        "postId": new_id(),
        "title": require_text(data, "title", 100),
        "body": require_text(data, "body", 2000),
        "authorId": user.user_id,  # 投稿者はトークンの sub。本文に authorId があっても使わない
        "authorName": profile.get("displayName", ""),
        "createdAt": now_iso(),
    }
    repo.put_post(post)
    return 201, post


def update_post(user, event, board_id, post_id):
    require_writer(user, board_id)
    data = parse_body(event)
    title = require_text(data, "title", 100)
    body = require_text(data, "body", 2000)
    try:
        # 「作成者が自分なら」という条件付きで更新する（DynamoDB が判定する）
        post = repo.update_post_by_author(board_id, post_id, user.user_id, title, body, now_iso())
    except repo.ConditionFailed:
        if repo.get_post(board_id, post_id) is None:
            raise ApiError(404, "post not found")
        raise ApiError(403, "only the author can edit this post")
    return 200, post


def delete_post(user, event, board_id, post_id):
    member = repo.get_member(board_id, user.user_id)
    if not policy.can_read_board(user, member):
        raise ApiError(403, "you are not a member of this board")
    post = repo.get_post(board_id, post_id)
    if post is None:
        raise ApiError(404, "post not found")
    if not policy.can_delete_post(user, post):
        raise ApiError(403, "only the author or a moderator can delete this post")
    try:
        # 運営者は条件なし、それ以外は「作成者が自分なら」の条件付きで削除する
        repo.delete_post(board_id, post_id, author_id=None if user.is_moderator else user.user_id)
    except repo.ConditionFailed:
        raise ApiError(403, "only the author can delete this post")
    return 200, {"deleted": post_id}


def list_comments(user, event, board_id, post_id):
    load_board_for_read(user, board_id)
    return 200, {"comments": repo.list_comments(board_id, post_id)}


def create_comment(user, event, board_id, post_id):
    require_writer(user, board_id)
    if repo.get_post(board_id, post_id) is None:
        raise ApiError(404, "post not found")
    data = parse_body(event)
    profile = my_profile(user)
    comment = {
        "boardId": board_id,
        "postId": post_id,
        "commentId": new_id(),
        "body": require_text(data, "body", 1000),
        "authorId": user.user_id,
        "authorName": profile.get("displayName", ""),
        "createdAt": now_iso(),
    }
    repo.put_comment(comment)
    return 201, comment


def _assignee(board_id, data):
    """担当者は、そのボードのメンバーの中からだけ選べる。"""
    assignee_id = data.get("assigneeId") or ""
    if not assignee_id:
        return "", ""
    target = repo.get_member(board_id, check_id(assignee_id, "assigneeId"))
    if target is None:
        raise ApiError(400, "assignee must be a member of this board")
    return assignee_id, target.get("displayName", "")


def _due(data):
    due = data.get("due") or ""
    if due and not DATE_RE.match(str(due)):
        raise ApiError(400, "due must be YYYY-MM-DD")
    return due


def list_tasks(user, event, board_id):
    load_board_for_read(user, board_id)
    return 200, {"tasks": repo.list_tasks(board_id)}


def create_task(user, event, board_id):
    require_writer(user, board_id)
    data = parse_body(event)
    assignee_id, assignee_name = _assignee(board_id, data)
    now = now_iso()
    task = {
        "boardId": board_id,
        "taskId": new_id(),
        "title": require_text(data, "title", 100),
        "status": "todo",
        "due": _due(data),
        "assigneeId": assignee_id,
        "assigneeName": assignee_name,
        "createdBy": user.user_id,
        "createdAt": now,
        "updatedAt": now,
        "version": 1,  # 楽観的ロックの版。更新のたびに 1 増える
    }
    repo.put_task(task)
    return 201, task


def update_task(user, event, board_id, task_id):
    member = repo.get_member(board_id, user.user_id)
    task = repo.get_task(board_id, task_id)
    if task is None:
        raise ApiError(404, "task not found")
    if not policy.can_update_task(user, member, task):
        raise ApiError(403, "only the creator, the assignee or a board admin can update this task")
    data = parse_body(event)
    version = data.get("version")
    if not isinstance(version, int):
        raise ApiError(400, "version (int) is required")
    status = data.get("status", task["status"])
    if status not in TASK_STATUSES:
        raise ApiError(400, "status must be todo, doing or done")
    assignee_id, assignee_name = _assignee(board_id, data) if "assigneeId" in data else (task.get("assigneeId", ""), task.get("assigneeName", ""))
    updated = {
        **task,
        "title": require_text(data, "title", 100) if "title" in data else task["title"],
        "status": status,
        "due": _due(data) if "due" in data else task.get("due", ""),
        "assigneeId": assignee_id,
        "assigneeName": assignee_name,
        "updatedAt": now_iso(),
    }
    try:
        result = repo.update_task_with_version(updated, version)
    except repo.ConditionFailed:
        # ほかの人が先に更新していた（version が進んでいた）
        raise ApiError(409, "this task was updated by someone else. reload and try again")
    return 200, result


def list_my_tasks(user, event):
    return 200, {"tasks": repo.list_my_tasks(user.user_id)}


def list_all_boards(user, event):
    # グループのチェックも、API の中で必ず行う（画面でメニューを隠すだけでは足りない）
    if not policy.can_list_all_boards(user):
        raise ApiError(403, "moderators only")
    return 200, {"boards": repo.list_all_boards()}


# ---------- ルーティング ----------
ROUTES = {
    "GET /api/me": get_me,
    "GET /api/boards": list_boards,
    "POST /api/boards": create_board,
    "GET /api/boards/{boardId}": get_board,
    "POST /api/boards/{boardId}/members": invite_member,
    "DELETE /api/boards/{boardId}/members/{userId}": remove_member,
    "GET /api/boards/{boardId}/posts": list_posts,
    "POST /api/boards/{boardId}/posts": create_post,
    "PUT /api/boards/{boardId}/posts/{postId}": update_post,
    "DELETE /api/boards/{boardId}/posts/{postId}": delete_post,
    "GET /api/boards/{boardId}/posts/{postId}/comments": list_comments,
    "POST /api/boards/{boardId}/posts/{postId}/comments": create_comment,
    "GET /api/boards/{boardId}/tasks": list_tasks,
    "POST /api/boards/{boardId}/tasks": create_task,
    "PUT /api/boards/{boardId}/tasks/{taskId}": update_task,
    "GET /api/my/tasks": list_my_tasks,
    "GET /api/admin/boards": list_all_boards,
}
PATH_PARAMS = ("boardId", "userId", "postId", "taskId")


def handler(event, context):
    route = event.get("routeKey", "")
    if route == "GET /api/health":
        return response(200, {"status": "ok"})  # 認証なしのルート（動作確認・WAF の実験用）
    fn = ROUTES.get(route)
    if fn is None:
        return response(404, {"message": "not found"})
    try:
        user = current_user(event)
        params = event.get("pathParameters") or {}
        args = [check_id(params[p], p) for p in PATH_PARAMS if p in params]
        status, body = fn(user, event, *args)
        return response(status, body)
    except ApiError as err:
        return response(err.status, {"message": err.message})
    except Exception:  # 想定外のエラーは中身を返さず、ログにだけ出す
        traceback.print_exc()
        return response(500, {"message": "internal error"})
