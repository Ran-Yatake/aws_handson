"""認可のルールを、AWS を使わずに手元で確かめる（06 章）。

lambda/api/policy.py（本物のルール）と、この下の「やってはいけない例」を同じ場面で比べます。

使い方:
    python authz_demo.py
"""
import os
import sys

# Lambda のコード（lambda/api）を読み込めるようにする
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lambda", "api"))

import policy  # noqa: E402
from auth import User  # noqa: E402

# ---------- 登場人物とデータ（架空） ----------
aoi = User(user_id="u-aoi", username="aoi")  # 写真部の admin
ren = User(user_id="u-ren", username="ren")  # 写真部の member
sora = User(user_id="u-sora", username="sora")  # 写真部ではない人（軽音部）
mod = User(user_id="u-mod", username="mod", groups=["moderators"])  # サイトの運営者

board = {"boardId": "b-photo", "name": "写真部", "ownerId": "u-aoi"}
members = {
    "u-aoi": {"userId": "u-aoi", "role": "admin"},
    "u-ren": {"userId": "u-ren", "role": "member"},
}
post_by_ren = {"postId": "p-1", "authorId": "u-ren", "title": "次の撮影会"}
task = {"taskId": "t-1", "createdBy": "u-aoi", "assigneeId": "u-ren", "title": "機材の予約"}


def member_of(user):
    return members.get(user.user_id)


# ---------- やってはいけない例 ----------
def bad_can_read_board(user, request_board_id):
    # NG: 「ボード ID を知っている＝見てよい」と考えている（メンバーかどうかを調べていない）
    return bool(request_board_id)


def bad_can_edit_post(user, post, request_body):
    # NG: 画面から送られてきた authorId を信じている（本文はだれでも書き換えられる）
    return request_body.get("authorId") == post["authorId"]


def bad_can_list_all_boards(user, request_body):
    # NG: 画面から送られてきた isAdmin を信じている（ボタンを隠しても、リクエストは自由に作れる）
    return request_body.get("isAdmin") is True


# ---------- 比べる ----------
def row(scene, good, bad):
    mark = lambda ok: "許可" if ok else "拒否"  # noqa: E731
    if bad and not good:
        warn = "  ← 危ない！ 許可してはいけない操作を許可している"
    elif good and not bad:
        warn = "  ← 正しい利用者が使えない"
    else:
        warn = ""
    print(f"- {scene}")
    print(f"    正しい実装: {mark(good)} ／ やってはいけない例: {mark(bad)}{warn}")


def only(scene, good, note=""):
    print(f"- {scene}")
    print(f"    正しい実装: {'許可' if good else '拒否'}{note}")


def main():
    print("=== ボードの中身を見る ===")
    row("ren（メンバー）が写真部を見る", policy.can_read_board(ren, member_of(ren)), bad_can_read_board(ren, "b-photo"))
    row("sora（メンバーでない）が写真部を見る", policy.can_read_board(sora, member_of(sora)), bad_can_read_board(sora, "b-photo"))
    row("運営者が写真部を見る（見るだけ）", policy.can_read_board(mod, member_of(mod)), bad_can_read_board(mod, "b-photo"))

    print("\n=== 投稿を編集する ===")
    row("ren が自分の投稿を編集", policy.can_edit_post(ren, post_by_ren), bad_can_edit_post(ren, post_by_ren, {"authorId": "u-ren"}))
    row("aoi が ren の投稿を編集（authorId を偽装）", policy.can_edit_post(aoi, post_by_ren), bad_can_edit_post(aoi, post_by_ren, {"authorId": "u-ren"}))

    print("\n=== 投稿を削除する ===")
    only("aoi（ボードの admin）が ren の投稿を削除", policy.can_delete_post(aoi, post_by_ren), "（ボードの admin でも、他人の投稿は消せない）")
    only("運営者が ren の投稿を削除", policy.can_delete_post(mod, post_by_ren), "（moderators グループ）")

    print("\n=== タスクを更新する ===")
    for who in (aoi, ren, sora):
        only(f"{who.username} がタスク「機材の予約」を更新", policy.can_update_task(who, member_of(who), task))

    print("\n=== 全ボードの一覧（運営者だけ） ===")
    row("sora が isAdmin=true を付けて呼ぶ", policy.can_list_all_boards(sora), bad_can_list_all_boards(sora, {"isAdmin": True}))
    row("運営者が呼ぶ", policy.can_list_all_boards(mod), bad_can_list_all_boards(mod, {}))

    print("\nポイント: 「だれか」はトークンのクレーム（sub・cognito:groups）から、")
    print("「何をしてよいか」はサーバーにあるデータ（メンバーの項目・投稿の authorId）から決める。")
    print("リクエストの本文や画面の状態は、利用者がいくらでも書き換えられる。")


if __name__ == "__main__":
    main()
