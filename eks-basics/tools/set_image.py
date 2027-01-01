"""manifests/ の中のイメージの住所を、自分のアカウント ID に書きかえる（04 章の最初に 1 回だけ）。

教材のマニフェストには、見本のアカウント ID 123456789012 が書いてあります。
AWS に聞いた自分の ID に置きかえます。--undo で見本に戻します（Git に入れる前に）。

使い方:
  python tools/set_image.py
  python tools/set_image.py --undo
"""
import argparse
import re
from pathlib import Path

SAMPLE = "123456789012"
MANIFESTS = Path(__file__).resolve().parent.parent / "manifests"
# <12 桁>.dkr.ecr.<リージョン>.amazonaws.com の 12 桁だけを対象にする
IMAGE = re.compile(r"\b(\d{12})(?=\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com/)")


def rewrite(folder: Path, account: str) -> int:
    changed = 0
    for path in sorted(folder.rglob("*.yaml")):
        old = path.read_bytes().decode("utf-8")
        new = IMAGE.sub(account, old)
        if new != old:
            path.write_bytes(new.encode("utf-8"))
            changed += 1
            print(f"  書きかえ: {path.relative_to(folder).as_posix()}")
    return changed


def main() -> None:
    p = argparse.ArgumentParser(description="マニフェストのイメージの住所を自分のアカウントに合わせる")
    p.add_argument("--undo", action="store_true", help="見本の ID に戻す")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    if args.undo:
        account = SAMPLE
    else:
        from aws_common import connect

        account = connect(args.region)[1]["Account"]
    print(f"{rewrite(MANIFESTS, account)} 個のファイルを書きかえました。")


if __name__ == "__main__":
    main()
