"""画像の状態を表示する（API の GET /api/images/{imageId} を呼ぶ）。

    python status.py <imageId>           # 今の状態
    python status.py <imageId> --wait    # 終わるまで待つ
"""
import argparse
import json

import api_client


def main() -> None:
    parser = argparse.ArgumentParser(description="画像の状態を表示する")
    parser.add_argument("image_id")
    parser.add_argument("--wait", action="store_true")
    args = parser.parse_args()
    if args.wait:
        api_client.wait_until_final(args.image_id)
    else:
        print(json.dumps(api_client.get_image(args.image_id), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
