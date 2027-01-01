"""モデルを選ぶ。本物（Bedrock）も、まねのモデルも、converse(**kwargs) という同じ形で呼べる。"""
import json
from pathlib import Path

from .mock_model import MockModel

CATALOG = {k: v for k, v in json.loads((Path(__file__).parent / "models.json").read_text(encoding="utf-8")).items()
           if not k.startswith("_")}


def bedrock_client(session=None):
    import boto3
    from botocore.config import Config

    return (session or boto3.Session()).client(
        "bedrock-runtime",
        config=Config(connect_timeout=5, read_timeout=60, retries={"mode": "standard", "total_max_attempts": 3}),
    )


def resolve(name: str) -> str:
    """"haiku" のような短い名前を、モデル ID に直す。ID をそのまま渡してもよい"""
    return CATALOG[name]["modelId"] if name in CATALOG else name


def open_model(name: str):
    """（converse を持つもの, モデル ID）を返す。mock / mock-careless / mock-obedient は AWS を使わない"""
    if name.startswith("mock"):
        return MockModel(name.partition("-")[2] or "good"), name
    return bedrock_client(), resolve(name)


def cost_usd(model_id: str, input_tokens: int, output_tokens: int) -> float:
    for m in CATALOG.values():
        if m["modelId"] == model_id:
            return (input_tokens * m["inputPer1M"] + output_tokens * m["outputPer1M"]) / 1_000_000
    return 0.0
