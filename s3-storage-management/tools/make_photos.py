"""なみおと写真館のダミー写真（ノイズ入りの PNG）と、大きなダミー動画を作る。AWS には接続しない。

使い方:
  python make_photos.py                # photos/ に作る
  python make_photos.py --movie-mb 40  # ダミー動画の大きさを変える（既定 20 MiB）
"""
import argparse
import os
import random
import struct
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent

# (保存先, 幅, 高さ, 色, ノイズの強さ)  ノイズを強くすると圧縮されにくく、ファイルが大きくなる
PHOTOS = [
    ("originals/wedding-001.png", 480, 320, (230, 170, 180), 60),
    ("originals/wedding-002.png", 480, 320, (180, 200, 235), 60),
    ("originals/family-001.png", 480, 320, (190, 225, 180), 60),
    ("retouched/wedding-001.png", 480, 320, (128, 128, 128), 60),  # 同じ名前で中身が違う（上書きの実験用）
    ("deliveries/wedding-001-web.png", 360, 240, (230, 170, 180), 40),
    ("small/thumbnail-001.png", 60, 40, (230, 170, 180), 0),
    ("uploads/customer-001.png", 360, 240, (240, 210, 140), 40),
]


def png_bytes(width, height, color, noise, seed):
    """標準ライブラリだけで、グラデーション＋ノイズの PNG を作る"""
    rnd = random.Random(seed)
    rows = bytearray()
    for y in range(height):
        rows.append(0)  # この行のフィルターなし
        shade = 0.6 + 0.4 * y / height
        for _ in range(width):
            for c in color:
                n = rnd.randint(-noise, noise) if noise else 0
                rows.append(max(0, min(255, int(c * shade) + n)))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b"")


def main():
    p = argparse.ArgumentParser(description="ダミーの写真と動画を作る")
    p.add_argument("--out", default=str(HERE / "photos"), help="保存先のフォルダ")
    p.add_argument("--movie-mb", type=int, default=20, help="ダミー動画の大きさ（MiB、11〜200）")
    args = p.parse_args()
    if not 11 <= args.movie_mb <= 200:
        p.error("--movie-mb は 11〜200 で指定してください")

    out = Path(args.out)
    for i, (name, w, h, color, noise) in enumerate(PHOTOS):
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png_bytes(w, h, color, noise, seed=i))
        print(f"{path.stat().st_size / 1024:>9.1f} KB  {name}")

    memo = out / "uploads" / "customer-memo.txt"
    memo.write_text("これは架空のお客さんのメモです。写真ではありません。\n", encoding="utf-8")
    print(f"{memo.stat().st_size / 1024:>9.1f} KB  uploads/customer-memo.txt")

    movie = out / "movie" / "wedding-movie.bin"
    movie.parent.mkdir(parents=True, exist_ok=True)
    with open(movie, "wb") as f:
        for _ in range(args.movie_mb):
            f.write(os.urandom(1024 * 1024))
    print(f"{movie.stat().st_size / 1024:>9.1f} KB  movie/wedding-movie.bin")
    print(f"\n{out} に作りました。")


if __name__ == "__main__":
    main()
