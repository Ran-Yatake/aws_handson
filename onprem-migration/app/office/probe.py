"""1 秒ごとに注文台帳を見て、「書き込めなかった時間」を測る（社内 PC で動かす。Ctrl+C で終わり）

  python3 /opt/office/probe.py

見るだけで、注文は入れない。社内 PC の Python は 3.9 なので、新しい書き方は使わない。
"""
import argparse
import datetime
import json
import time
import urllib.request


def look(url, timeout=3):
    """(サーバーの名前, 書き込めるか) を返す。つながらないときは ("つながらない", False)"""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            body = json.load(response)
        return body["server"], bool(body["writable"])
    except Exception:
        return "つながらない", False


class Recorder:
    """状態が変わったときだけ表示し、書き込めなかった時間を足していく"""

    def __init__(self, out=print):
        self.out, self.state, self.down_since, self.outages = out, None, None, []

    def add(self, now, server, writable):
        if (server, writable) != self.state:
            self.out(f"{now:%H:%M:%S}  {server}  {'書き込める' if writable else '書き込めない'}")
            self.state = (server, writable)
        if not writable and self.down_since is None:
            self.down_since = now
        elif writable and self.down_since is not None:
            self.outages.append((self.down_since, now))
            self.out(f"{now:%H:%M:%S}  → 書き込めなかった時間: {(now - self.down_since).total_seconds():.0f} 秒")
            self.down_since = None

    def finish(self, now):
        if self.down_since is not None:
            self.outages.append((self.down_since, now))
            self.out("（書き込めないまま、測るのを終えました）")
        total = sum((end - start).total_seconds() for start, end in self.outages)
        self.out(f"\n止まった回数 {len(self.outages)} 回 / 書き込めなかった時間の合計 {total:.0f} 秒（{total / 60:.1f} 分）")
        return total


def main():
    parser = argparse.ArgumentParser(description="書き込めなかった時間を測る（Ctrl+C で終わり）")
    parser.add_argument("--url", default="http://orders.asagiri.internal/api/status")
    args = parser.parse_args()
    recorder = Recorder(out=lambda text: print(text, flush=True))
    print("測り始めました。終えるときは Ctrl+C", flush=True)
    try:
        while True:
            server, writable = look(args.url)
            recorder.add(datetime.datetime.now(), server, writable)
            time.sleep(1)
    except KeyboardInterrupt:
        recorder.finish(datetime.datetime.now())


if __name__ == "__main__":
    main()
