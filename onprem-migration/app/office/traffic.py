"""社員の代わりに注文を入れ続け、「受け付けた注文」を控えておく（社内 PC で動かす）

  python3 /opt/office/traffic.py run               注文を入れ続ける（Ctrl+C で終わり）
  python3 /opt/office/traffic.py run --no-cancel   取り消しだけは行わない（DMS のフルロードの間はこちら）
  python3 /opt/office/traffic.py check             控えた注文が、いま全部そろっているかを確かめる

社内 PC の Python は 3.9 なので、新しい書き方は使わない。
"""
import argparse
import json
import os
import random
import time
import urllib.error
import urllib.request

LEDGER = os.path.expanduser("~/accepted-orders.json")


def call(base, method, path, body=None):
    """(HTTP の番号, 中身) を返す。つながらないときの番号は 0"""
    data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
    request = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        error.close()
        return error.code, {}
    except Exception:
        return 0, {}


def load(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path, ledger):
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(ledger, f, ensure_ascii=False)
    os.replace(path + ".new", path)


def step(base, ledger, rnd, cancel=True):
    """1 回分の操作。サーバーが「受け付けた」と答えたものだけを、控えに書く"""
    alive = [n for n, state in ledger.items() if state == "ある"]
    choice = rnd.random()
    if cancel and choice < 0.15 and len(alive) > 5:
        order_no = rnd.choice(alive)
        code, _ = call(base, "POST", f"/api/orders/{order_no}/cancel")
        # 返事が来ない・途中で失敗したときは、消えたかどうか分からない
        ledger[order_no] = {200: "消した", 0: "不明", 500: "不明"}.get(code, ledger[order_no])
        return "取り消し", code
    if choice < 0.35 and alive:
        return "状態を進める", call(base, "POST", f"/api/orders/{rnd.choice(alive)}/advance")[0]
    items = [{"product_id": p, "quantity": rnd.randint(1, 3)} for p in rnd.sample(range(1, 9), rnd.randint(1, 3))]
    code, body = call(base, "POST", "/api/orders", {"customer_id": rnd.randint(1, 60), "items": items, "memo": "traffic"})
    if code == 201:
        ledger[body["order_no"]] = "ある"
    return "新しい注文", code


def check(base, ledger):
    """控えと、いまのアプリの答えを比べる"""
    lost = revived = unknown = 0
    for order_no, state in ledger.items():
        code, _ = call(base, "GET", f"/api/orders/{order_no}") if state != "不明" else (None, {})
        if code not in (200, 404):
            unknown += 1
        elif state == "ある" and code == 404:
            lost += 1
            print(f"  - 消えている: {order_no}")
        elif state == "消した" and code == 200:
            revived += 1
            print(f"  - 取り消したのに残っている: {order_no}")
    print(f"控え {len(ledger)} 件: 消えた注文 {lost} 件 / 取り消したのに残った注文 {revived} 件 / 確かめられなかった {unknown} 件")
    if not ledger:
        print("控えが空です。先に run を動かしてください")
    return 1 if lost or revived or unknown or not ledger else 0


def run(base, interval, cancel):
    ledger, rnd, accepted, refused = load(LEDGER), random.Random(), 0, 0
    print("注文を入れ始めました。終えるときは Ctrl+C", flush=True)
    try:
        while True:
            action, code = step(base, ledger, rnd, cancel)
            save(LEDGER, ledger)
            if code in (200, 201):
                accepted += 1
                if accepted % 10 == 0:
                    print(f"{time.strftime('%H:%M:%S')}  受け付けられた操作 {accepted} 回 / 断られた操作 {refused} 回", flush=True)
            elif code != 400:  # 400 は「もう発送済みなので進められない」。サーバーの不調ではないので数えない
                refused += 1
                print(f"{time.strftime('%H:%M:%S')}  {action}: 断られました（{code or 'つながらない'}）", flush=True)
            time.sleep(interval)
    except KeyboardInterrupt:
        save(LEDGER, ledger)
        print(f"\n受け付けられた操作 {accepted} 回 / 断られた操作 {refused} 回。控えは {LEDGER}")


def main():
    parser = argparse.ArgumentParser(description="社員の代わりに注文を入れ続ける・控えと照らし合わせる")
    parser.add_argument("command", choices=["run", "check"])
    parser.add_argument("--base", default="http://orders.asagiri.internal")
    parser.add_argument("--interval", type=float, default=2.0, help="操作と操作の間（秒）")
    parser.add_argument("--no-cancel", action="store_true", help="取り消しを行わない（フルロードの間に使う）")
    args = parser.parse_args()
    if args.command == "check":
        raise SystemExit(check(args.base, load(LEDGER)))
    run(args.base, args.interval, not args.no_cancel)


if __name__ == "__main__":
    main()
