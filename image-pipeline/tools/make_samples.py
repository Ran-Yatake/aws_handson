"""実習用のサンプル画像を、Pillow で図形を描いて作る（実在の写真や著作物は使わない）。

    python make_samples.py            # tools/samples/ に作る

できるファイル:
  landscape.jpg    風景（空・太陽・山・湖）           → 公開されるはず
  pet.png          ペット（図形で描いた猫の顔）         → 公開されるはず
  flowers.jpg      花だん                              → 公開されるはず
  sign_text.png    大きな文字の看板                    → Text ラベル → 人の確認待ち（06 章）
  broken.jpg       JPEG のふりをした壊れたファイル      → InvalidImage（07 章）
  huge_pixels.png  ファイルは小さいが画素数が巨大な画像  → ImageTooLarge（07 章）
  too_big.jpg      ファイルの大きさが上限（5 MB）を超える → S3 が受け取らない（04 章）
"""
import os
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "samples"


def font(size: int):
    try:
        return ImageFont.load_default(size=size)  # Pillow 10.1 以降
    except TypeError:
        return ImageFont.load_default()


def landscape(path: Path) -> None:
    w, h = 1280, 800
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):  # 夕焼けのグラデーション
        t = y / h
        d.line([(0, y), (w, y)], fill=(int(250 - 120 * t), int(150 - 60 * t), int(90 + 110 * t)))
    d.ellipse([900, 160, 1060, 320], fill=(255, 220, 120))  # 太陽
    d.polygon([(0, 620), (260, 300), (520, 620)], fill=(70, 90, 120))  # 山
    d.polygon([(300, 620), (640, 250), (980, 620)], fill=(50, 70, 100))
    d.polygon([(760, 620), (1060, 380), (1280, 560), (1280, 620)], fill=(80, 100, 130))
    d.rectangle([0, 620, w, h], fill=(60, 110, 160))  # 湖
    for i in range(12):  # 湖に映る光
        x = 900 + random.randint(-80, 80)
        y = 640 + i * 12
        d.line([(x - 40, y), (x + 40, y)], fill=(255, 210, 140), width=3)
    img.save(path, quality=90)


def pet(path: Path) -> None:
    img = Image.new("RGB", (800, 800), (230, 240, 250))
    d = ImageDraw.Draw(img)
    d.polygon([(190, 300), (240, 110), (360, 250)], fill=(240, 160, 80))  # 耳
    d.polygon([(610, 300), (560, 110), (440, 250)], fill=(240, 160, 80))
    d.ellipse([170, 200, 630, 640], fill=(245, 175, 95))  # 顔
    d.ellipse([290, 360, 350, 430], fill=(40, 40, 40))  # 目
    d.ellipse([450, 360, 510, 430], fill=(40, 40, 40))
    d.polygon([(380, 470), (420, 470), (400, 495)], fill=(230, 100, 120))  # 鼻
    for dy in (-15, 10, 35):  # ひげ
        d.line([(330, 490 + dy), (180, 470 + dy * 2)], fill=(90, 60, 40), width=4)
        d.line([(470, 490 + dy), (620, 470 + dy * 2)], fill=(90, 60, 40), width=4)
    img.save(path)


def flowers(path: Path) -> None:
    img = Image.new("RGB", (1000, 700), (150, 200, 120))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 1000, 250], fill=(170, 210, 240))
    rnd = random.Random(7)
    for _ in range(40):
        x, y = rnd.randint(30, 970), rnd.randint(290, 680)
        color = rnd.choice([(230, 70, 90), (250, 200, 60), (200, 120, 220), (255, 255, 255)])
        d.line([(x, y), (x, y + 40)], fill=(60, 130, 60), width=4)
        for dx, dy in ((-14, 0), (14, 0), (0, -14), (0, 14)):
            d.ellipse([x + dx - 12, y + dy - 12, x + dx + 12, y + dy + 12], fill=color)
        d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=(250, 230, 120))
    img.save(path, quality=90)


def sign_text(path: Path) -> None:
    # 文字がはっきり写った画像（個人情報などが写り込んでいるかもしれない、のたとえ）
    img = Image.new("RGB", (1200, 800), (245, 245, 240))
    d = ImageDraw.Draw(img)
    d.rectangle([80, 120, 1120, 680], fill=(255, 255, 255), outline=(30, 30, 30), width=8)
    d.text((140, 180), "OPEN 10:00", font=font(150), fill=(20, 20, 20))
    d.text((140, 400), "TEL 000-0000-0000", font=font(110), fill=(20, 20, 20))
    img.save(path)


def broken(path: Path) -> None:
    # 先頭だけ JPEG の印（FF D8 FF）で、中身はでたらめ
    path.write_bytes(b"\xff\xd8\xff\xe0" + os.urandom(20000))


def huge_pixels(path: Path) -> None:
    # 8000 x 8000 = 6,400 万画素。白一色なので PNG にすると数十 KB しかない
    img = Image.new("1", (8000, 8000), 1)
    img.save(path, optimize=True)


def too_big(path: Path, limit_mb: float = 5.0) -> None:
    # ノイズ（圧縮しにくい）の JPEG で、上限より大きいファイルを作る
    side = 1600
    while True:
        img = Image.frombytes("RGB", (side, side), os.urandom(side * side * 3))
        img.save(path, quality=95)
        if path.stat().st_size > limit_mb * 1024 * 1024 + 100_000:
            return
        side += 400


def main() -> None:
    random.seed(1)
    OUT.mkdir(exist_ok=True)
    makers = [
        ("landscape.jpg", landscape),
        ("pet.png", pet),
        ("flowers.jpg", flowers),
        ("sign_text.png", sign_text),
        ("broken.jpg", broken),
        ("huge_pixels.png", huge_pixels),
        ("too_big.jpg", too_big),
    ]
    for name, maker in makers:
        path = OUT / name
        maker(path)
        print(f"{name:16} {path.stat().st_size:>12,} バイト")
    print(f"\n作成しました: {OUT}")


if __name__ == "__main__":
    main()
