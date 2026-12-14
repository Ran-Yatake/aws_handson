"""ゲームサーバー（Go）をいくつか起動し、終わったら起動し直す「サーバーの番人」（04 章〜）

  python run_servers.py               2 つのプロセスを、ポート 7001・7002 で動かす
  python run_servers.py --count 4     4 つ動かす（bots.py でたくさん対戦させるとき）

やっていること:
  ① get_compute_auth_token で認証トークンを取る（短時間で失効するので、期限が近づいたら取り直す）
  ② 環境変数でトークンなどを渡して、ゲームサーバーを起動する
  ③ ゲームサーバーが出した「RESULT {...}」の行を、report-result の Lambda に送る（試合結果の報告）
  ④ 1 試合ごとにプロセスが終わるので、また起動する
Ctrl+C で全部止めます。止めても、登録したコンピュートは残ります（08 章で解除）。
"""

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import boto3

from stack_outputs import REGION, get_outputs

ROOT = Path(__file__).resolve().parent.parent
COMPUTE_FILE = Path(__file__).parent / ".compute.json"
DEFAULT_BIN = ROOT / "server" / ("starpick-server.exe" if os.name == "nt" else "starpick-server")
RESULT_PREFIX = "RESULT "

gamelift = boto3.client("gamelift", region_name=REGION)
lambda_client = boto3.client("lambda", region_name=REGION)

stop = threading.Event()
print_lock = threading.Lock()
token_lock = threading.Lock()
token_cache = {"token": None, "expires": datetime.min.replace(tzinfo=timezone.utc)}
procs = {}


def say(prefix, text):
    with print_lock:
        print(f"{prefix} {text}", flush=True)


def auth_token(info):
    """① 認証トークンを取る。残りが 5 分を切っていたら取り直す"""
    with token_lock:
        left = (token_cache["expires"] - datetime.now(timezone.utc)).total_seconds()
        if left < 300:
            res = gamelift.get_compute_auth_token(FleetId=info["fleetId"], ComputeName=info["computeName"])
            token_cache["token"] = res["AuthToken"]
            token_cache["expires"] = res["ExpirationTimestamp"]
            say("[番人]", f"認証トークンを取得しました（期限: {res['ExpirationTimestamp']:%H:%M:%S} UTC）")
        return token_cache["token"]


def report(prefix, result_json, function_name):
    """③ 試合結果を Lambda に送る（ゲームサーバー側の AWS 認証情報で呼ぶ。プレイヤーは呼べない）"""
    res = lambda_client.invoke(FunctionName=function_name, Payload=result_json.encode("utf-8"))
    body = json.loads(res["Payload"].read() or b"null")
    if res.get("FunctionError"):
        say(prefix, f"結果の記録に失敗: {body}")
        return
    if body.get("duplicate"):
        say(prefix, f"この試合はすでに記録済みです: {body['matchId']}")
        return
    rows = ", ".join(f"{r['playerId']} {r['result']} {r['ratingBefore']}→{r['ratingAfter']}" for r in body["players"])
    say(prefix, f"結果を記録しました: {rows}")


def run_slot(port, info, server_bin, function_name):
    prefix = f"[{port}]"
    while not stop.is_set():
        env = os.environ.copy()
        env.update(
            {
                "GAMELIFT_SDK_ENDPOINT": info["sdkEndpoint"],
                "GAMELIFT_FLEET_ID": info["fleetId"],
                "GAMELIFT_COMPUTE_NAME": info["computeName"],
                "GAMELIFT_AUTH_TOKEN": auth_token(info),
                # 同じ PC で動かすプロセスごとに、別の ID にする
                "GAMELIFT_PROCESS_ID": f"starpick-{port}-{int(time.time())}",
            }
        )
        # ② ゲームサーバーを起動（標準出力と標準エラーをまとめて読む）
        proc = subprocess.Popen(
            [str(server_bin), "-port", str(port)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        procs[port] = proc
        for line in proc.stdout:
            line = line.rstrip()
            if line.startswith(RESULT_PREFIX):
                try:
                    report(prefix, line[len(RESULT_PREFIX):], function_name)
                except Exception as err:  # noqa: BLE001
                    say(prefix, f"結果の送信でエラー: {err}")
            elif line:
                say(prefix, line)
        proc.wait()
        if stop.is_set():
            break
        say(prefix, f"プロセスが終了しました（code={proc.returncode}）。2 秒後に起動し直します")
        time.sleep(2)  # ④


def main():
    parser = argparse.ArgumentParser(description="ゲームサーバーを起動し続ける")
    parser.add_argument("--count", type=int, default=2, help="同時に動かすプロセスの数")
    parser.add_argument("--base-port", type=int, default=7001)
    parser.add_argument("--server-bin", default=str(DEFAULT_BIN), help="ゲームサーバーの実行ファイル")
    args = parser.parse_args()

    if not COMPUTE_FILE.exists():
        sys.exit("先に python register_compute.py でコンピュートを登録してください")
    server_bin = Path(args.server_bin)
    if not server_bin.exists():
        sys.exit(f"{server_bin} がありません。server フォルダで go build -o {server_bin.name} . を実行してください")
    info = json.loads(COMPUTE_FILE.read_text(encoding="utf-8"))
    function_name = get_outputs()["ReportResultFunctionName"]

    for i in range(args.count):
        port = args.base_port + i
        threading.Thread(target=run_slot, args=(port, info, server_bin, function_name), daemon=True).start()
    say("[番人]", f"{args.count} 個のゲームサーバーを起動しました（Ctrl+C で停止）")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop.set()
        for proc in procs.values():
            if proc.poll() is None:
                proc.terminate()
        say("[番人]", "停止しました")


if __name__ == "__main__":
    main()
