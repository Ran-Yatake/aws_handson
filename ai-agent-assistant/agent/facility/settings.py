"""上限や会社のルールの値。環境変数で変えられるものは、ここだけで読む。"""
import os


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


# ---- 会議室のルール ----
OPEN_TIME = "09:00"
CLOSE_TIME = "18:00"
SLOT_MINUTES = 30
MAX_BOOKING_MINUTES = 240
MAX_DAYS_AHEAD = 30

# ---- 備品のルール ----
MAX_LOAN_DAYS = 14

# ---- 承認の有効期限（分） ----
CONFIRM_MINUTES = _int("CONFIRM_MINUTES", 10)  # 本人の確認
GROUP_APPROVAL_MINUTES = _int("GROUP_APPROVAL_MINUTES", 24 * 60)  # 総務の承認

# ---- エージェントの上限 ----
MAX_MODEL_CALLS = _int("MAX_MODEL_CALLS", 8)  # 1 回の頼みごとで、モデルを呼ぶ回数
MAX_TOOL_CALLS = _int("MAX_TOOL_CALLS", 12)  # 1 回の頼みごとで、道具を使う回数
DEADLINE_SECONDS = _int("DEADLINE_SECONDS", 60)  # 1 回の頼みごとにかけてよい時間
MAX_OUTPUT_TOKENS = _int("MAX_OUTPUT_TOKENS", 2000)  # モデルの 1 回の返事の長さ
MAX_INPUT_CHARS = _int("MAX_INPUT_CHARS", 1000)  # 利用者の 1 回の文の長さ
DAILY_TOKENS = _int("DAILY_TOKENS", 300_000)  # 1 人が 1 日に使えるトークン

# 総務の担当者のグループ（Cognito のグループ名と同じ）
ADMIN_GROUP = "soumu"
