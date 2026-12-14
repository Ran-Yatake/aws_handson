"""ffmpeg でテストパターン（または自分で作った動画）を IVS に配信する（04 章。OBS を使えない人向け）。

    python test_stream.py                     # テストパターン（testsrc2）+ 440 Hz の音 + 時計を 720p で送る
    python test_stream.py --minutes 5         # 5 分で止める（既定は 10 分。止めるときは Ctrl + C）
    python test_stream.py --size 854x480 --bitrate 1200
    python test_stream.py --file my_video.mp4 # 自分で撮った・作った動画をくり返し送る
    python test_stream.py --dry-run           # 実行せずに、コマンドだけ表示する（キーは伏せ字）

ストリームキーは画面に出さず、boto3 で読んで ffmpeg に直接渡します。
"""
import argparse
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from stream_key import current_key, mask
from stack_outputs import get


def font_option() -> str:
    """drawtext で使うフォント。OS ごとに、ありそうなものを選ぶ（なければ fontconfig に任せる）。"""
    candidates = {
        "Windows": ["C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/consola.ttf"],
        "Darwin": ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf"],
    }.get(platform.system(), [])
    for path in candidates:
        if Path(path).exists():
            # フィルターの中では「:」に意味があるので、C: の「:」をエスケープする
            return "fontfile='" + path.replace(":", "\\:") + "':"
    return ""


def build_command(url: str, args) -> list[str]:
    width, height = args.size.split("x")
    gop = str(args.fps * 2)  # キーフレームの間隔は 2 秒（IVS の推奨）。長いと遅延が増える
    if args.file:
        # 自分で作った動画を、実際の速さ（-re）で、くり返し（-stream_loop -1）送る
        inputs = ["-re", "-stream_loop", "-1", "-i", args.file]
        maps = ["-map", "0:v:0", "-map", "0:a:0?"]
        vf = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={args.fps}"
    else:
        # testsrc2: 動く色の帯。sine: 440 Hz のピー音。どちらも ffmpeg が作る素材なので著作物ではない
        inputs = [
            "-re", "-f", "lavfi", "-i", f"testsrc2=size={args.size}:rate={args.fps}",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
        ]
        maps = ["-map", "0:v", "-map", "1:a"]
        vf = ""
    if not args.no_clock:
        # 画面に「いまの時刻」を焼き込む。視聴ページの時計と比べると、遅延が分かる
        # %X は「時:分:秒」。フィルターの中の「:」は「\:」と書く
        clock = (f"drawtext={font_option()}text='%{{localtime\\:%X}}':"
                 "fontsize=72:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=12:x=40:y=40")
        vf = f"{vf},{clock}" if vf else clock
    command = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-stats", *inputs, *maps]
    if vf:
        command += ["-vf", vf]
    command += [
        "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency", "-profile:v", "main",
        "-pix_fmt", "yuv420p", "-r", str(args.fps),
        "-b:v", f"{args.bitrate}k", "-maxrate", f"{args.bitrate}k", "-bufsize", f"{args.bitrate * 2}k",
        "-g", gop, "-keyint_min", gop, "-sc_threshold", "0",
        "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
        "-t", str(args.minutes * 60),
        "-f", "flv", url,
    ]
    return command


def main() -> None:
    parser = argparse.ArgumentParser(description="ffmpeg でテスト配信する")
    parser.add_argument("--size", default="1280x720", help="映像の大きさ（既定 1280x720）")
    parser.add_argument("--fps", type=int, default=30, help="フレームレート（既定 30）")
    parser.add_argument("--bitrate", type=int, default=2500, help="映像のビットレート kbps（既定 2500。BASIC は 3500 まで）")
    parser.add_argument("--minutes", type=int, default=10, help="この分数で止める（既定 10）")
    parser.add_argument("--file", help="テストパターンの代わりに送る、自分で作った動画ファイル")
    parser.add_argument("--no-clock", action="store_true", help="時計を焼き込まない（フォントのエラーが出るとき）")
    parser.add_argument("--dry-run", action="store_true", help="実行せずにコマンドを表示する")
    args = parser.parse_args()

    if args.file and not Path(args.file).exists():
        raise SystemExit(f"ファイルが見つかりません: {args.file}")
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg が見つかりません。02 章の手順でインストールし、ターミナルを開き直してください。")

    key = current_key()["value"]
    url = get("IngestServer") + key
    command = build_command(url, args)
    shown = " ".join(c if c != url else get("IngestServer") + mask(key) for c in command)
    print("実行するコマンド（キーは伏せ字）:\n" + shown + "\n")
    if args.dry_run:
        return
    print("配信を始めます。止めるときは Ctrl + C を押してください。")
    try:
        sys.exit(subprocess.call(command))
    except KeyboardInterrupt:
        print("\n止めました。")


if __name__ == "__main__":
    main()
