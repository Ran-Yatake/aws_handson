"""Pillow の Lambda レイヤーを作る（Docker は不要）。

pip に「Lambda の環境（Linux・arm64・Python 3.12）用のビルド済みファイル（wheel）」を
指定してダウンロードさせ、layers/pillow/python/ に展開する。
自分の PC が Windows や Mac でも、Lambda で動く Pillow を用意できる。

使い方（tools フォルダで、venv を有効にしてから）:
    python build_layer.py
    python build_layer.py --target <別のフォルダ>   # 出力先を変えたいとき
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAYER_DIR = ROOT / "layers" / "pillow"


def main() -> None:
    parser = argparse.ArgumentParser(description="Pillow の Lambda レイヤーを作る")
    parser.add_argument("--target", default=str(LAYER_DIR), help="レイヤーのフォルダ（この中の python/ に入れる）")
    args = parser.parse_args()

    layer_dir = Path(args.target).resolve()
    python_dir = layer_dir / "python"  # Lambda はレイヤーの python/ を import の対象にする
    requirements = LAYER_DIR / "requirements.txt"

    cmd = [
        sys.executable, "-m", "pip", "install",
        "-r", str(requirements),
        "--target", str(python_dir),
        "--platform", "manylinux_2_28_aarch64",  # Lambda の arm64（Graviton）用
        "--implementation", "cp",
        "--python-version", "3.12",               # Lambda のランタイムに合わせる
        "--only-binary=:all:",                    # ソースからのビルド（コンパイラが必要）をしない
        "--upgrade",
        "--no-compile",
    ]
    print("実行するコマンド:")
    print("  " + " ".join(cmd))
    result = subprocess.run(cmd)
    if result.returncode != 0:
        raise SystemExit("pip install に失敗しました。インターネットへの接続と pip のバージョンを確認してください。")

    if not (python_dir / "PIL").is_dir():
        raise SystemExit(f"{python_dir / 'PIL'} が見つかりません。出力を確認してください。")
    size_mb = sum(p.stat().st_size for p in python_dir.rglob("*") if p.is_file()) / 1024 / 1024
    print(f"\nできました: {python_dir}（約 {size_mb:.1f} MB）")
    print("次は infra フォルダで npx cdk synth -q を実行してください。")


if __name__ == "__main__":
    main()
