"""サムネイルを作る Lambda（Step Functions の Parallel の 1 本目から呼ばれる）。

入力: {"bucket", "key", "imageId", "testMode", "retryCount"}
出力: {"thumbKey", "width", "height", "format"}

エラーの名前（例外のクラス名）が、そのまま Step Functions の Error になる。
- TransientError  : 一時的なエラー → Retry でやり直す
- InvalidImage    : 画像として読めない → やり直しても直らない（Retry しない）
- ImageTooLarge   : 画素数が多すぎる → やり直しても直らない
- SimulatedCrash  : 学習用。サムネイルを書いたあとで落ちる（補償処理の体験）
"""
import io
import os

import boto3
from PIL import Image, ImageOps, UnidentifiedImageError

s3 = boto3.client("s3")

MAX_PIXELS = int(os.environ.get("MAX_PIXELS", "25000000"))
THUMB_SIZE = int(os.environ.get("THUMB_SIZE", "320"))

# Pillow 自身の「画素数が多すぎる画像」の検査も、同じ上限にそろえる
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class TransientError(Exception):
    """一時的なエラー（やり直せば成功するかもしれない）。"""


class InvalidImage(Exception):
    """画像として読めない。"""


class ImageTooLarge(Exception):
    """画素数が上限を超えている。"""


class SimulatedCrash(Exception):
    """学習用: 処理の途中で落ちたことにする。"""


def thumb_key(image_id: str) -> str:
    # 画像 ID から決まる名前にする → 2 回実行しても同じ場所に上書きされるだけ（冪等）
    return f"thumbnails/{image_id}.jpg"


def make_thumbnail(data: bytes) -> tuple[bytes, int, int, str]:
    """画像のバイト列から、JPEG のサムネイルを作る。"""
    try:
        img = Image.open(io.BytesIO(data))  # ここではヘッダーだけを読む（軽い）
        width, height = img.size
        fmt = img.format or "?"
    except Image.DecompressionBombError as e:
        # Pillow の検査（上限の 2 倍を超える画素数）にかかった
        raise ImageTooLarge(str(e)) from e
    except UnidentifiedImageError as e:
        raise InvalidImage(f"画像として読めません: {e}") from e
    except (OSError, SyntaxError, ValueError) as e:
        # ヘッダーが途中で切れている・壊れているなど
        raise InvalidImage(f"画像のヘッダーが読めません: {e}") from e

    if width * height > MAX_PIXELS:
        # 展開する前に止める（巨大な画像はメモリを使い切ってしまう）
        raise ImageTooLarge(f"{width}x{height} = {width * height} pixels > {MAX_PIXELS}")

    try:
        img = ImageOps.exif_transpose(img)  # スマートフォンの写真の向きを直す
        img = img.convert("RGB")
        img.thumbnail((THUMB_SIZE, THUMB_SIZE))
    except (OSError, SyntaxError, Image.DecompressionBombError) as e:
        # ヘッダーは正しいが中身が壊れている画像など
        raise InvalidImage(f"画像の展開に失敗しました: {e}") from e

    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85)
    return out.getvalue(), width, height, fmt


def handler(event, context):
    bucket = event["bucket"]
    key = event["key"]
    image_id = event["imageId"]
    test_mode = event.get("testMode") or "none"
    retry_count = int(event.get("retryCount") or 0)
    print(f"imageId={image_id} key={key} testMode={test_mode} retryCount={retry_count}")

    # 学習用: 最初の 2 回だけ失敗する（3 回目で成功）→ Retry の体験
    if test_mode == "flaky" and retry_count < 2:
        raise TransientError(f"わざと一時的に失敗しました（{retry_count + 1} 回目）")

    try:
        obj = s3.get_object(Bucket=bucket, Key=key)
    except s3.exceptions.NoSuchKey as e:
        raise InvalidImage(f"元の画像がありません: {key}") from e
    data = obj["Body"].read()

    body, width, height, fmt = make_thumbnail(data)
    key_out = thumb_key(image_id)
    s3.put_object(Bucket=bucket, Key=key_out, Body=body, ContentType="image/jpeg")
    print(f"thumbnail saved: s3://{bucket}/{key_out} ({width}x{height} {fmt})")

    # 学習用: サムネイルを書いたあとで落ちる → Catch の補償処理で消されることを確かめる
    if test_mode == "crash":
        raise SimulatedCrash("わざとサムネイルを書いたあとで失敗しました")

    return {"thumbKey": key_out, "width": width, "height": height, "format": fmt}
