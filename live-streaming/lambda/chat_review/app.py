"""IVS Chat のメッセージレビューハンドラー（06 章）。

チャットのメッセージが部屋に届く前に、IVS Chat がこの Lambda を「同期で」呼びます。
返した ReviewResult（ALLOW / DENY）と Content で、メッセージを配る・書き換える・拒否するを決めます。

- NG ワード（NG_REPLACE_WORDS）は「＊」に置き換えて ALLOW
- URL・電話番号のような数字の並び（個人情報）は DENY（送った人だけにエラーが返る）

IVS Chat は 200 ミリ秒しか待ちません。間に合わないと、部屋の fallbackResult（この教材では ALLOW）で
処理されます。そのため、この関数は boto3 を import せず、ネットワークにも出ない「軽い」作りにしています。
NG ワードは環境変数で受け取ります（cdk.json の ngReplaceWords、または tools/chat_admin.py ngwords）。
"""
import json
import os
import re
import time

MAX_LENGTH = int(os.environ.get("MAX_LENGTH", "200"))
REPLACE_WORDS = [w.strip() for w in os.environ.get("NG_REPLACE_WORDS", "").split(",") if w.strip()]

# 拒否するパターン（学習用の簡単なもの）
URL_PATTERN = re.compile(r"(https?://|www\.)", re.IGNORECASE)
PHONE_PATTERN = re.compile(r"0\d{1,4}[-ー－\s]?\d{1,4}[-ー－\s]?\d{3,4}")


def _normalize(text: str) -> str:
    # 全角英数を半角に、英字を小文字にしてから比べる（「ＮＧ」と「ng」を同じに扱う）
    table = {chr(c): chr(c - 0xFEE0) for c in range(0xFF01, 0xFF5F)}
    return text.translate(str.maketrans(table)).lower()


def review(content: str) -> dict:
    """メッセージを判定する。戻り値は IVS Chat に返す形（Attributes は呼び出し元で足す）。"""
    text = (content or "").strip()
    if not text:
        return {"ReviewResult": "DENY", "Content": content or " ", "Reason": "空のメッセージは送れません"}
    if len(text) > MAX_LENGTH:
        return {"ReviewResult": "DENY", "Content": text[:MAX_LENGTH], "Reason": f"{MAX_LENGTH} 文字までです"}

    normalized = _normalize(text)
    if URL_PATTERN.search(normalized):
        return {"ReviewResult": "DENY", "Content": text, "Reason": "URL は投稿できません"}
    if PHONE_PATTERN.search(normalized):
        return {"ReviewResult": "DENY", "Content": text, "Reason": "電話番号のような数字は投稿できません（個人情報）"}

    # NG ワードは「＊」に置き換えて配る（全角・半角の違いは無視する）
    replaced = text
    hit = False
    for word in REPLACE_WORDS:
        pattern = re.compile(re.escape(_normalize(word)), re.IGNORECASE)
        # 位置は「正規化した文字列」で探し、元の文字列の同じ位置を伏せ字にする（文字数は変わらない）
        for m in list(pattern.finditer(_normalize(replaced))):
            replaced = replaced[: m.start()] + "＊" * (m.end() - m.start()) + replaced[m.end():]
            hit = True
    return {"ReviewResult": "ALLOW", "Content": replaced, "Moderated": hit}


def handler(event, context):
    started = time.perf_counter()
    result = review(event.get("Content", ""))

    # メッセージの Attributes はそのまま返す（返さないと消える）。印を付けておくと画面で使える
    attributes = dict(event.get("Attributes") or {})
    if result["ReviewResult"] == "DENY":
        # DENY のとき、Attributes.Reason は送った人に WebSocket のエラー（406）として届く
        attributes = {"Reason": result["Reason"]}
    elif result.get("Moderated"):
        attributes["moderated"] = "true"

    elapsed_ms = (time.perf_counter() - started) * 1000
    sender = (event.get("Sender") or {}).get("UserId", "?")
    # ログには判定の結果だけを書く（メッセージ本文はチャットのログ設定で別に残る）
    print(json.dumps({"messageId": event.get("MessageId"), "userId": sender,
                      "result": result["ReviewResult"], "moderated": bool(result.get("Moderated")),
                      "elapsedMs": round(elapsed_ms, 2)}, ensure_ascii=False))
    return {"ReviewResult": result["ReviewResult"], "Content": result["Content"], "Attributes": attributes}
