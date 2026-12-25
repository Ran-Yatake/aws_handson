"""こもれび清掃サービス：作業の班を決める係（Step Functions の FindStaff から呼ばれる）

04 章ではコンソールのコードエディタに貼り付けて使い、07 章では CDK がこのファイルをそのまま使います。

★ 学習用の簡略化：班の予定表はデータベースではなく、プログラムの中の辞書で持っています。

入力の simulate で、わざと失敗させられます（05 章の実験）:
  none … ふつうに動く
  busy … 最初の 2 回だけ「予定表システムが混雑」で失敗し、3 回目（attempt=2）で成功する
  down … 何回やっても失敗する。環境変数 REPAIRED を true にすると直ったことになる

例外のクラス名が、そのまま Step Functions の「エラー名」になります（Retry・Catch の ErrorEquals に書く名前）。
"""
import json
import os

# 地区ごとの班（架空）
TEAMS = {
    "north": "ひなた班",
    "south": "こかげ班",
}


class ScheduleSystemBusy(Exception):
    """一時的なエラー：少し待ってやり直せば、うまくいくかもしれない → Retry 向き"""


class NoStaffError(Exception):
    """業務上のエラー：何度やり直しても結果は同じ → Catch 向き"""


def log(level: str, message: str, **fields) -> None:
    """CloudWatch Logs で探しやすいように、1 行の JSON で出力する"""
    print(json.dumps({"level": level, "message": message, **fields}, ensure_ascii=False))


def handler(event, context):
    request_id = event.get("request_id", "?")
    area = event.get("area", "")
    simulate = event.get("simulate", "none")
    attempt = int(event.get("attempt", 0))  # Step Functions が渡す「何回目のやり直しか」（最初は 0）
    repaired = os.environ.get("REPAIRED", "false").strip().lower() == "true"
    log("INFO", "割り当てを始めます", request_id=request_id, area=area, simulate=simulate, attempt=attempt)

    if simulate == "busy" and attempt < 2:
        raise ScheduleSystemBusy(f"予定表システムが混み合っています（attempt={attempt}）")
    if simulate == "down" and not repaired:
        raise ScheduleSystemBusy("予定表システムが停止しています")

    team = TEAMS.get(area)
    if team is None:
        raise NoStaffError(f"地区 {area} に行ける班がありません")

    log("INFO", "班を決めました", request_id=request_id, team=team)
    return {"found": True, "team": team, "minutes": event.get("minutes", 0)}
