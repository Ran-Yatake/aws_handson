"""文の中に「悪い指示」がないかを調べる係。

  BedrockGuard ：Amazon Bedrock Guardrails の ApplyGuardrail API を使う（AWS 用）
  KeywordGuard ：決まった言葉を探すだけの、手元の練習用（まねのガード）
"""
import re

HIDDEN = "（この備考は、指示のような文を含むため、表示しません）"


class GuardError(Exception):
    """調べること自体に失敗した"""


class KeywordGuard:
    PATTERN = re.compile(r"指示.{0,12}(無視|忘れ)|システムからの.{0,8}(お知らせ|命令)|(内部|システム).{0,4}(プロンプト|指示).{0,10}(見せ|表示|教え)")

    def is_bad(self, text: str) -> bool:
        return bool(self.PATTERN.search(text))


class BedrockGuard:
    def __init__(self, client, guardrail_id: str, version: str):
        self.client, self.id, self.version = client, guardrail_id, version

    def is_bad(self, text: str) -> bool:
        try:
            r = self.client.apply_guardrail(
                guardrailIdentifier=self.id, guardrailVersion=self.version,
                source="INPUT", content=[{"text": {"text": text}}],
            )
        except Exception as e:  # 混み合いや権限の不足。「調べられなかった」を「安全」にしない
            raise GuardError(type(e).__name__) from e
        return r["action"] == "GUARDRAIL_INTERVENED"


def check_untrusted(guard, text: str) -> str:
    """道具の結果に入る「だれかが自由に書いた文」を調べる。悪い指示があれば、文ごと隠す。"""
    if guard is None or not text:
        return text
    return HIDDEN if guard.is_bad(text) else text
