"""03 章：道具を使うくり返しを、いちばん小さな形で書いたもの。

  python tools/first_loop.py                          まねのモデル（AWS も料金も不要）
  python tools/first_loop.py --model haiku            本物のモデル（料金がかかる）
  python tools/first_loop.py "カメラの在庫は？" --show 送ったもの・返ったものを全部表示する
"""
import argparse
import json

import common
from facility.models import open_model

STOCK = {"プロジェクター": 3, "Web カメラ": 4, "三脚": 2}

TOOLS = [{"toolSpec": {
    "name": "check_equipment",
    "description": "備品の在庫の数を調べる。keyword は備品の名前の一部。省くと、すべての備品を返す。",
    "inputSchema": {"json": {"type": "object", "properties": {"keyword": {"type": "string"}}}},
}}]


def check_equipment(keyword: str = "") -> dict:
    items = [{"name": n, "available": c} for n, c in STOCK.items() if keyword.replace(" ", "") in n.replace(" ", "")]
    return {"ok": bool(items), "items": items}


def show(title: str, data) -> None:
    print(f"\n--- {title} ---\n{json.dumps(data, ensure_ascii=False, indent=2)}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("text", nargs="?", default="プロジェクターの在庫はありますか？")
    p.add_argument("--model", default="mock")
    p.add_argument("--show", action="store_true")
    args = p.parse_args()
    model, model_id = open_model(args.model)

    messages = [{"role": "user", "content": [{"text": args.text}]}]
    print(f"あなた: {args.text}")
    for step in range(1, 6):  # 多くても 5 回で止める
        response = model.converse(
            modelId=model_id,
            system=[{"text": "社内の備品係です。在庫は必ず道具で調べます。今日は 2027-01-12 です。"}],
            messages=messages,
            toolConfig={"tools": TOOLS},
            inferenceConfig={"maxTokens": 1000},
        )
        message, reason = response["output"]["message"], response["stopReason"]
        messages.append(message)  # モデルの返事を、そのまま履歴に足す
        print(f"[{step} 回目] stopReason = {reason} / usage = {response['usage']['inputTokens']} + {response['usage']['outputTokens']}")
        if args.show:
            show("モデルの返事", message)
        if reason != "tool_use":
            print("アシスタント:", "".join(c.get("text", "") for c in message["content"]))
            return

        results = []
        for block in message["content"]:
            if "toolUse" in block:
                use = block["toolUse"]
                print(f"   道具を使う: {use['name']}({json.dumps(use['input'], ensure_ascii=False)})")
                # 道具を実行するのは、モデルではなく、このプログラム
                out = check_equipment(**use["input"]) if use["name"] == "check_equipment" else {"ok": False}
                results.append({"toolResult": {"toolUseId": use["toolUseId"], "content": [{"json": out}]}})
        messages.append({"role": "user", "content": results})  # 結果は user として返す
        if args.show:
            show("道具の結果", messages[-1])
    print("回数の上限になったので、止めました。")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        raise SystemExit(common.explain(e)) from None
