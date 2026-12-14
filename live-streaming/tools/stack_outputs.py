"""CloudFormation のスタックの出力（ApiUrl など）を読み込む。

    python stack_outputs.py          # 出力を一覧で表示する（ストリームキーの値は出力にない）
    python stack_outputs.py --web    # 視聴ページ用の設定ファイル web/config.json を書き出す
"""
import argparse
import functools
import json
from pathlib import Path

import boto3

STACK_NAME = "LiveStreamingStack"
REGION = "ap-northeast-1"
WEB_CONFIG = Path(__file__).resolve().parent.parent / "web" / "config.json"


@functools.lru_cache(maxsize=1)
def outputs() -> dict:
    cfn = boto3.client("cloudformation", region_name=REGION)
    stack = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]
    return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}


def get(key: str) -> str:
    try:
        return outputs()[key]
    except KeyError:
        raise SystemExit(f"スタックの出力に {key} がありません。03 章の cdk deploy が終わっているか確認してください。")


def write_web_config() -> None:
    # 視聴ページ（web/）が読む設定。どれも秘密ではない（再生 URL・API の URL は視聴者に見える値）
    # ★ ストリームキーは絶対にここに入れない（ブラウザに渡すと、だれでも配信できてしまう）
    config = {
        "apiUrl": get("ApiUrl").rstrip("/"),
        "playbackUrl": get("PlaybackUrl"),
        "chatEndpoint": get("ChatEndpoint"),
    }
    WEB_CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"書き出しました: {WEB_CONFIG}")
    print(json.dumps(config, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="スタックの出力を表示する")
    parser.add_argument("--web", action="store_true", help="web/config.json を書き出す")
    args = parser.parse_args()
    if args.web:
        write_web_config()
    else:
        for k, v in sorted(outputs().items()):
            print(f"{k:20} {v}")
