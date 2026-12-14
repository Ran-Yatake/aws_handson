"""わざと失敗させる・分かれ道を通らせるシナリオを実行する（04・06・07 章）。

    python scenarios.py --list
    python scenarios.py broken

先に python make_samples.py でサンプル画像を作っておくこと。
"""
import argparse
import time
from pathlib import Path

import boto3

import api_client
import stack_outputs

SAMPLES = Path(__file__).resolve().parent / "samples"


def sample(name: str) -> Path:
    path = SAMPLES / name
    if not path.is_file():
        raise SystemExit(f"{path} がありません。先に python make_samples.py を実行してください。")
    return path


def wrong_type() -> None:
    """API が受け付けない種類（GIF）を申告する → API が 400 で断る。"""
    api_client.upload_bytes(sample("pet.png").read_bytes(), "pet.gif", "GIF のつもり", content_type="image/gif")


def too_big() -> None:
    """大きさを小さく「うそ」の申告をして URL をもらい、5 MB を超えるファイルを送る → S3 が 403 で断る。"""
    path = sample("too_big.jpg")
    api_client.upload_bytes(path.read_bytes(), path.name, "大きすぎるファイル", declared_size=1000, wait=False)
    print("  → API のチェックはすり抜けても、POST ポリシーの content-length-range で S3 が断ります。")


def type_mismatch() -> None:
    """image/jpeg で URL をもらい、フォームの Content-Type を書き換えて送る → 署名と合わないので S3 が 403。"""
    path = sample("landscape.jpg")
    up = api_client.create_upload("種類の書き換え", "tools", "image/jpeg", path.stat().st_size)
    print(f"[1] imageId={up['imageId']}（image/jpeg で申請）")
    fields = dict(up["upload"]["fields"])
    fields["Content-Type"] = "text/html"  # 書き換える
    up["upload"]["fields"] = fields
    status, text = api_client.post_to_s3(up["upload"], path.read_bytes(), "landscape.html")
    print(f"[2] Content-Type を text/html に書き換えて送信 → S3 の応答: {status}（{api_client.s3_error_code(text)}）")


def broken() -> None:
    """JPEG のふりをした壊れたファイル → サムネイルの Lambda が InvalidImage → Catch → FAILED。"""
    api_client.upload_file(sample("broken.jpg"), "壊れた画像")


def huge() -> None:
    """ファイルは小さいが 6,400 万画素の画像 → ImageTooLarge → Catch → FAILED。"""
    api_client.upload_file(sample("huge_pixels.png"), "画素数が巨大な画像")


def flaky() -> None:
    """サムネイルの Lambda が 2 回だけ一時的に失敗 → Retry（指数バックオフ）で 3 回目に成功 → PUBLISHED。"""
    api_client.upload_file(sample("landscape.jpg"), "再試行で成功する風景", test_mode="flaky")


def crash() -> None:
    """サムネイルを書いたあとで落ちる → Catch → 補償処理でサムネイルを消す → FAILED。"""
    image_id = api_client.upload_file(sample("flowers.jpg"), "途中で落ちる花だん", test_mode="crash")
    if image_id:
        s3 = boto3.client("s3", region_name=stack_outputs.REGION)
        key = f"thumbnails/{image_id}.jpg"
        res = s3.list_objects_v2(Bucket=stack_outputs.get("BucketName"), Prefix=key)
        left = res.get("KeyCount", 0)
        print(f"  S3 の {key}: {'残っている（補償処理を確認）' if left else 'ない（補償処理で消えた）'}")


def review() -> None:
    """大きな文字の看板 → DetectLabels が Text を返す → 要確認ラベル → PENDING_REVIEW（人の確認待ち）。"""
    api_client.upload_file(sample("sign_text.png"), "お店の看板", owner="aoi")


def direct_put() -> None:
    """API を通さずに、自分の権限で uploads/ に直接置く → 「アップロード待ち」の項目がないので処理しない。"""
    s3 = boto3.client("s3", region_name=stack_outputs.REGION)
    image_id = f"{int(time.time() * 1000):013d}-direct00"
    key = f"uploads/{image_id}.jpg"
    s3.put_object(Bucket=stack_outputs.get("BucketName"), Key=key, Body=sample("landscape.jpg").read_bytes(), ContentType="image/jpeg")
    print(f"s3://{stack_outputs.get('BucketName')}/{key} に置きました。")
    print("Step Functions のコンソールで、最新の実行が ClaimImage → AlreadyHandled で終わることを確認してください。")


SCENARIOS = {
    "wrong-type": wrong_type,
    "too-big": too_big,
    "type-mismatch": type_mismatch,
    "broken": broken,
    "huge": huge,
    "flaky": flaky,
    "crash": crash,
    "review": review,
    "direct-put": direct_put,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="わざと失敗させるシナリオ")
    parser.add_argument("name", nargs="?", choices=sorted(SCENARIOS))
    parser.add_argument("--list", action="store_true", help="シナリオの一覧")
    args = parser.parse_args()
    if args.list or not args.name:
        for name, fn in SCENARIOS.items():
            print(f"{name:14} {fn.__doc__.strip().splitlines()[0]}")
        return
    print(f"=== {args.name} ===")
    SCENARIOS[args.name]()


if __name__ == "__main__":
    main()
