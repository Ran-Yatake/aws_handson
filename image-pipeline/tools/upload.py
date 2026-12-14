"""画像を 1 枚投稿する（画面の「投稿」と同じ手順）。

    python upload.py samples/landscape.jpg --title "夕焼けの山"
    python upload.py samples/pet.png --title "うちの犬" --owner aoi
"""
import argparse
from pathlib import Path

import api_client


def main() -> None:
    parser = argparse.ArgumentParser(description="画像を投稿する")
    parser.add_argument("file", type=Path)
    parser.add_argument("--title", default="tools からの投稿")
    parser.add_argument("--owner", default="tools")
    parser.add_argument("--test-mode", default="none", choices=["none", "flaky", "crash"])
    parser.add_argument("--no-wait", action="store_true", help="アップロードしたら待たずに終わる")
    args = parser.parse_args()
    if not args.file.is_file():
        raise SystemExit(f"ファイルがありません: {args.file}（先に python make_samples.py を実行）")
    api_client.upload_file(args.file, args.title, args.owner, args.test_mode, wait=not args.no_wait)


if __name__ == "__main__":
    main()
