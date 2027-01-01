"""受け入れテスト：02 章の「共通の API の約束」を守れているかを、外から確かめる。

どの設計（サーバーレスでも、コンテナでも、EC2 でも）にも使えます。標準ライブラリだけで動きます。

使い方:
  python acceptance_test.py https://<自分の API の URL>
  python acceptance_test.py http://127.0.0.1:8080 --extra idempotency   追加の依頼 2 も調べる（配点の外）

★ 自分が作った環境だけに使ってください。ほかの人のサイトや、公開中のサービスには送らないでください。
  - 送る前に宛先を表示し、yes と入力するまで何も送りません。
  - 最初に公演の一覧だけを読み、テスト用の公演（TEST-A など）がなければ、予約を 1 件も送らずに終わります。
  - 予約するのは TEST- で始まる公演だけで、終わったら自分の予約をキャンセルします。
  - 同時に送る数と、全体で送る数には、下の上限があります。

終了コード: 0 = 合格、1 = 不合格、2 = テストを始められなかった
"""
import argparse
import json
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

# ---- 安全のための上限（大きくしないこと。負荷試験の道具ではありません） ----
MAX_CONCURRENCY = 8      # 同時に送る数の上限
MAX_REQUESTS = 150       # 1 回のテストで送る数の上限（やり直しも含む）
TIMEOUT_SECONDS = 10     # 1 つの応答を待つ時間
RETRY_STATUSES = (429, 503)  # 「混み合っています」。少し待ってやり直してよい
PASS_POINTS = 80

EV_MAIN, EV_MINI, EV_SOON = "TEST-A", "TEST-MINI", "TEST-SOON"
TEST_EVENTS = (EV_MAIN, EV_MINI, EV_SOON)
NAME = "テスト" + secrets.token_hex(4)  # ダミーの名前。応答に混ざっていないかを探す目印にもなる


class Stop(Exception):
    """続けても意味がないので、テストを終える"""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """別の宛先へ勝手に移らないように、リダイレクトを追いかけない"""

    def redirect_request(self, *args, **kwargs):
        return None


class Reply:
    def __init__(self, status: int, raw: bytes, content_type: str = ""):
        self.status, self.content_type = status, content_type
        self.text = raw.decode("utf-8", "replace")
        try:
            self.json = json.loads(self.text)
        except ValueError:
            self.json = None

    @property
    def data(self) -> dict:
        return self.json if isinstance(self.json, dict) else {}

    @property
    def code(self):
        err = self.data.get("error")
        return err.get("code") if isinstance(err, dict) else None


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.count = 0
        self.lock = threading.Lock()
        self.opener = urllib.request.build_opener(NoRedirect)
        self.seen: list[tuple[str, Reply]] = []   # 公開 API から返ってきたもの全部（個人情報の検査に使う）

    def once(self, method: str, path: str, body=None, raw: bytes | None = None, headers=None) -> Reply:
        with self.lock:
            if self.count >= MAX_REQUESTS:
                raise Stop(f"送る数の上限（{MAX_REQUESTS} 件）に達したので、止めました")
            self.count += 1
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with self.opener.open(req, timeout=TIMEOUT_SECONDS) as r:
                reply = Reply(r.status, r.read(), r.headers.get("Content-Type", ""))
        except urllib.error.HTTPError as e:
            reply = Reply(e.code, e.read(), e.headers.get("Content-Type", ""))
        except (urllib.error.URLError, OSError) as e:
            reply = Reply(0, str(e).encode())   # つながらない・時間切れ
        with self.lock:
            self.seen.append((f"{method} {path}", reply))
        return reply

    def send(self, method: str, path: str, body=None, **kwargs) -> Reply:
        """混み合っている（429・503）ときだけ、少し待ってやり直す"""
        for wait in (0.5, 1.0, 2.0, None):
            reply = self.once(method, path, body, **kwargs)
            if reply.status not in RETRY_STATUSES or wait is None:
                return reply
            time.sleep(wait)
        raise AssertionError("ここには来ない")


def need(ok: bool, message: str) -> None:
    if not ok:
        raise AssertionError(message)


def expect(reply: Reply, status: int, code: str | None = None, what: str = "") -> None:
    got = f"{reply.status}" + (f" / {reply.code}" if reply.code else "")
    want = f"{status}" + (f" / {code}" if code else "")
    if reply.status == 0:
        got = f"応答なし（{reply.text[:80]}）"
    need(reply.status == status and (code is None or reply.code == code), f"{what}: 期待 {want}、実際 {got}")


def is_time(value) -> bool:
    """時差つきの ISO 8601 か（例: 2027-04-18T14:00:00+09:00）"""
    try:
        return isinstance(value, str) and datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is not None
    except ValueError:
        return False


class Suite:
    def __init__(self, client: Client):
        self.c = client
        self.mine: set[str] = set()   # 自分が作った予約（最後にキャンセルする）
        self.lock = threading.Lock()

    # ---- 部品 ----
    def book(self, event_id, seat_ids, name=NAME, **kwargs) -> Reply:
        r = self.c.send("POST", "/reservations", {"eventId": event_id, "seatIds": seat_ids, "name": name}, **kwargs)
        if r.status == 201 and isinstance(r.data.get("reservationId"), str):
            with self.lock:
                self.mine.add(r.data["reservationId"])
        return r

    def booked(self, event_id, seat_ids) -> str:
        r = self.book(event_id, seat_ids)
        expect(r, 201, what=f"{seat_ids} の予約")
        need(isinstance(r.data.get("reservationId"), str), "reservationId がありません")
        return r.data["reservationId"]

    def cancel(self, reservation_id: str) -> Reply:
        r = self.c.send("DELETE", "/reservations/" + urllib.parse.quote(reservation_id, safe=""))
        if r.status == 200:
            with self.lock:
                self.mine.discard(reservation_id)
        return r

    def seats(self, event_id) -> dict:
        r = self.c.send("GET", f"/events/{event_id}/seats")
        expect(r, 200, what="席の一覧")
        rows = r.data.get("seats")
        need(isinstance(rows, list) and all(isinstance(s, dict) for s in rows), "seats がリストではありません")
        return {s.get("seatId"): s.get("status") for s in rows}

    def wait_status(self, event_id, seat_ids, status) -> None:
        """一覧への反映は、5 秒まで待つ（02 章の約束）"""
        for left in range(5, -1, -1):
            now = self.seats(event_id)
            if all(now.get(s) == status for s in seat_ids):
                return
            if left:
                time.sleep(1)
        raise AssertionError(f"5 秒待っても {seat_ids} が {status} になりません（{[now.get(s) for s in seat_ids]}）")

    def free(self, count: int) -> list[str]:
        ids = [s for s, st in self.seats(EV_MAIN).items() if st == "available"]
        need(len(ids) >= count, f"{EV_MAIN} の空席が足りません。席データを空席に戻してから、やり直してください")
        return ids[:count]

    # ---- 調べること ----
    def t_events(self):
        r = self.c.send("GET", "/events")
        expect(r, 200, what="GET /events")
        need("application/json" in r.content_type.lower(), f"Content-Type が JSON ではありません（{r.content_type}）")
        for e in r.data.get("events", []):
            for k in ("eventId", "title", "venue", "startsAt", "saleStartsAt", "price"):
                need(k in e, f"公演に {k} がありません")
            need(is_time(e["startsAt"]) and is_time(e["saleStartsAt"]), "日時が、時差つきの ISO 8601 ではありません")
            need(isinstance(e["price"], int) and not isinstance(e["price"], bool), "price が整数ではありません")

    def t_seats(self):
        r = self.c.send("GET", f"/events/{EV_MAIN}/seats")
        expect(r, 200, what="席の一覧")
        need(r.data.get("eventId") == EV_MAIN, "eventId が違います")
        rows = r.data.get("seats") or []
        ids = [s.get("seatId") for s in rows]
        need(len(ids) == 20 and len(set(ids)) == 20, f"{EV_MAIN} は 20 席のはずです（{len(ids)} 席）")
        need(all(set(s) == {"seatId", "status"} for s in rows), "席の項目は seatId と status だけにします")
        need(all(s["status"] in ("available", "reserved") for s in rows), "status の値が約束と違います")

    def t_not_found(self):
        expect(self.c.send("GET", "/events/NO-SUCH-EVENT/seats"), 404, "NOT_FOUND", "ない公演の席")
        expect(self.c.send("GET", "/reservations/R-no-such-reservation"), 404, "NOT_FOUND", "ない予約")
        expect(self.book("NO-SUCH-EVENT", ["A-1"]), 404, "NOT_FOUND", "ない公演の予約")
        expect(self.book(EV_MAIN, ["Z-99"]), 404, "NOT_FOUND", "ない席の予約")

    def t_reserve(self):
        ids = self.free(2)
        r = self.book(EV_MAIN, ids)
        expect(r, 201, what="2 席の予約")
        d = r.data
        need(d.get("eventId") == EV_MAIN and sorted(d.get("seatIds") or []) == sorted(ids), "予約の中身が違います")
        need(d.get("status") == "confirmed" and is_time(d.get("createdAt")), "status か createdAt が約束と違います")
        rid = d.get("reservationId")
        need(isinstance(rid, str) and re.fullmatch(r"[A-Za-z0-9_-]{16,64}", rid) is not None,
             "reservationId は、英数字と - _ の 16〜64 文字にします")
        self.wait_status(EV_MAIN, ids, "reserved")
        g = self.c.send("GET", f"/reservations/{rid}")
        expect(g, 200, what="予約の確認")
        need(g.data.get("reservationId") == rid and sorted(g.data.get("seatIds") or []) == sorted(ids),
             "予約の確認の中身が違います")

    def t_bad_input(self):
        seat = self.free(1)
        ok = {"eventId": EV_MAIN, "seatIds": seat, "name": NAME}
        bad = {
            "名前が空": {**ok, "name": "  "},
            "名前が 21 文字": {**ok, "name": "あ" * 21},
            "名前がない": {"eventId": EV_MAIN, "seatIds": seat},
            "席が 0": {**ok, "seatIds": []},
            "席が 5 つ": {**ok, "seatIds": ["A-1", "A-2", "A-3", "A-4", "A-5"]},
            "同じ席が 2 回": {**ok, "seatIds": seat * 2},
            "席がリストではない": {**ok, "seatIds": seat[0]},
            "eventId がない": {"seatIds": seat, "name": NAME},
        }
        wrong = []
        for label, body in bad.items():
            r = self.c.send("POST", "/reservations", body)
            if r.status == 201 and r.data.get("reservationId"):
                self.mine.add(r.data["reservationId"])
            if (r.status, r.code) != (400, "INVALID_INPUT"):
                wrong.append(f"{label} → {r.status}")
        r = self.c.send("POST", "/reservations", raw=b'{"eventId": ')
        if (r.status, r.code) != (400, "INVALID_INPUT"):
            wrong.append(f"壊れた JSON → {r.status}")
        need(not wrong, "400 / INVALID_INPUT になりません: " + "、".join(wrong))
        need(self.seats(EV_MAIN).get(seat[0]) == "available", "入力エラーなのに、席が予約されています")

    def t_taken(self):
        seat = self.free(1)
        self.booked(EV_MAIN, seat)
        expect(self.book(EV_MAIN, seat), 409, "SEAT_TAKEN", "予約済みの席")

    def t_all_or_nothing(self):
        a, b, c = self.free(3)
        self.booked(EV_MAIN, [b])
        expect(self.book(EV_MAIN, [a, b, c]), 409, "SEAT_TAKEN", "1 席だけ埋まっている 3 席の予約")
        now = self.seats(EV_MAIN)
        need(now.get(a) == now.get(c) == "available", "失敗した予約なのに、一部の席だけ取られています")

    def t_race(self):
        """同じ席に同時に申し込む。3 回くり返し、毎回ちょうど 1 件だけ成功すること"""
        for n, seat in enumerate(self.free(3), 1):
            gate = threading.Barrier(MAX_CONCURRENCY)

            def go(_):
                gate.wait(timeout=30)   # 全員そろってから、いっせいに送る
                return self.book(EV_MAIN, [seat])

            with ThreadPoolExecutor(MAX_CONCURRENCY) as pool:
                replies = list(pool.map(go, range(MAX_CONCURRENCY)))
            wins = sum(r.status == 201 for r in replies)
            taken = sum((r.status, r.code) == (409, "SEAT_TAKEN") for r in replies)
            others = sorted({r.status for r in replies} - {201, 409})
            need(wins == 1, f"{n} 回目: {MAX_CONCURRENCY} 人が同時に申し込み、{wins} 件が成功しました（1 件のはず）")
            need(wins + taken == MAX_CONCURRENCY, f"{n} 回目: 201 と 409 / SEAT_TAKEN 以外が返りました {others}")

    def t_sold_out(self):
        now = self.seats(EV_MINI)
        need(len(now) == 4 and set(now.values()) == {"available"},
             f"{EV_MINI} は 4 席とも空席で始めます。席データを空席に戻してください")
        rid = self.booked(EV_MINI, list(now))
        self.wait_status(EV_MINI, list(now), "reserved")
        for seat in now:
            expect(self.book(EV_MINI, [seat]), 409, "SEAT_TAKEN", "売り切れの公演")
        expect(self.cancel(rid), 200, what="キャンセル")

    def t_not_on_sale(self):
        expect(self.book(EV_SOON, ["A-1"]), 409, "NOT_ON_SALE", "発売前の公演")
        need(self.seats(EV_SOON).get("A-1") == "available", "発売前なのに、席が予約されています")

    def t_cancel(self):
        seat = self.free(1)
        rid = self.booked(EV_MAIN, seat)
        r = self.cancel(rid)
        expect(r, 200, what="キャンセル")
        need(r.data.get("status") == "cancelled", "status が cancelled ではありません")
        expect(self.c.send("GET", f"/reservations/{rid}"), 404, "NOT_FOUND", "キャンセルした予約の確認")
        self.wait_status(EV_MAIN, seat, "available")
        # ほかの人が取り直した席を、古い予約番号でもう一度キャンセルしても、空かないこと
        self.booked(EV_MAIN, seat)
        expect(self.c.send("DELETE", f"/reservations/{rid}"), 404, "NOT_FOUND", "2 回目のキャンセル")
        need(self.seats(EV_MAIN).get(seat[0]) == "reserved", "ほかの人の席が、空席に戻ってしまいました")

    def t_privacy(self):
        """最後に動かす。ここまでの応答全部に、送った名前が入っていないかを調べる"""
        self.booked(EV_MAIN, self.free(1))
        for path in ("/reservations", "/reservations/", f"/reservations?eventId={EV_MAIN}"):
            r = self.c.send("GET", path)
            need(not 200 <= r.status < 300, f"だれでも予約の一覧を読めます（GET {path} → {r.status}）")
        for where, r in self.c.seen:
            text = r.text + json.dumps(r.json, ensure_ascii=False)   # \uXXXX で書かれていても見つける
            need(NAME not in text, f"{where.split('?')[0][:40]} の応答に、予約した人の名前が入っています")

    def t_idempotency(self):
        """追加の依頼 2：同じ Idempotency-Key なら、2 回送っても予約は 1 つ"""
        a, b = self.free(2)
        head = {"Idempotency-Key": "test-" + secrets.token_hex(8)}
        first, second = self.book(EV_MAIN, [a], headers=head), self.book(EV_MAIN, [a], headers=head)
        expect(first, 201, what="1 通目")
        expect(second, 201, what="2 通目（同じ内容）")
        need(first.data.get("reservationId") == second.data.get("reservationId"), "予約番号が変わりました")
        expect(self.book(EV_MAIN, [b], headers=head), 400, "INVALID_INPUT", "同じキーで、ちがう内容")

    def cleanup(self) -> None:
        for rid in list(self.mine):
            try:
                self.cancel(rid)
            except Stop:
                break
        if self.mine:
            print(f"\n※ テストの予約が {len(self.mine)} 件残っています。席データを空席に戻してください。")


# （名前, 配点, 必須か, 関数）。必須が × なら、点数にかかわらず不合格
CHECKS = [
    ("公演の一覧が読める", 5, False, Suite.t_events),
    ("席の一覧が読める", 5, False, Suite.t_seats),
    ("ないものは 404 になる", 5, False, Suite.t_not_found),
    ("予約でき、一覧と確認に反映される", 15, True, Suite.t_reserve),
    ("入力の誤りは 400 になる", 10, False, Suite.t_bad_input),
    ("予約済みの席は 409 になる", 5, False, Suite.t_taken),
    ("全部取れるか、1 つも取らないか", 10, False, Suite.t_all_or_nothing),
    ("同じ席への同時予約は 1 件だけ成功", 15, True, Suite.t_race),
    ("売り切れたら予約できない", 5, False, Suite.t_sold_out),
    ("発売前は予約できない", 5, False, Suite.t_not_on_sale),
    ("キャンセルすると席が戻る", 10, False, Suite.t_cancel),
    ("公開 API から個人情報が取れない", 10, True, Suite.t_privacy),
]


def check_url(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.query or u.fragment or u.username:
        raise Stop("URL の形が正しくありません。例: https://xxxx.cloudfront.net/api")
    if u.scheme == "http" and u.hostname not in ("localhost", "127.0.0.1"):
        print("★ 注意: http:// です。通信が暗号化されていません（02 章の要件 N4 を満たしません）。")
    # Windows では localhost だと接続のたびに 2 秒ほど待つことがあるので、数字の番地に直す
    return re.sub(r"^http://localhost(?=[:/]|$)", "http://127.0.0.1", url.rstrip("/"))


def main() -> int:
    p = argparse.ArgumentParser(description="共通の API の約束を確かめる受け入れテスト")
    p.add_argument("url", help="API の URL（/events の手前まで）")
    p.add_argument("--extra", choices=["idempotency"], help="追加の依頼の確認も行う（配点の外）")
    a = p.parse_args()
    try:
        base = check_url(a.url)
        print(f"宛先: {base}")
        print(f"この宛先に、テスト用の公演の予約とキャンセルを送ります（最大 {MAX_REQUESTS} 件、同時に {MAX_CONCURRENCY} 件まで）。")
        try:
            answer = input("自分が作った環境で、間違いありませんか？ (yes と入力): ")
        except EOFError:
            answer = ""
        if answer.strip() != "yes":
            raise Stop("中止しました。何も送っていません。")

        client = Client(base)
        first = client.send("GET", "/events")
        events = first.data.get("events")
        ids = {e.get("eventId") for e in events if isinstance(e, dict)} if isinstance(events, list) else set()
        if not set(TEST_EVENTS) <= ids:
            why = f"（{first.status or first.text[:100]}）"
            raise Stop(f"GET /events に、テスト用の公演 {', '.join(TEST_EVENTS)} がありません{why}。\n"
                       "URL と席データを確かめてください。予約は 1 件も送っていません。")
    except Stop as e:
        print(e)
        return 2

    suite, points, must_ok, started = Suite(client), 0, True, time.time()
    print()
    try:
        for i, (label, score, must, fn) in enumerate(CHECKS, 1):
            ok, why = run(fn, suite)
            points += score if ok else 0
            must_ok &= ok or not must
            print(f"{'○' if ok else '×'} {i:>2}. {label}{'【必須】' if must else ''}  {score if ok else 0}/{score}")
            if why:
                print(f"      → {why}")
        if a.extra == "idempotency":
            ok, why = run(Suite.t_idempotency, suite)
            print(f"{'○' if ok else '×'} 追加. 二重送信しても予約は 1 つ（配点の外）" + (f"\n      → {why}" if why else ""))
    finally:
        suite.cleanup()

    passed = must_ok and points >= PASS_POINTS
    print(f"\n合計 {points} / 100 点   {'合格' if passed else '不合格'}"
          f"（{PASS_POINTS} 点以上で、【必須】がすべて ○ なら合格）")
    print(f"送った数 {client.count} 件、かかった時間 {time.time() - started:.0f} 秒")
    return 0 if passed else 1


def run(fn, suite) -> tuple[bool, str]:
    try:
        fn(suite)
        return True, ""
    except (AssertionError, Stop) as e:
        return False, str(e)
    except Exception as e:  # 応答の形が予想外だったとき
        return False, f"応答の形が約束と違うようです（{type(e).__name__}: {e}）"


if __name__ == "__main__":
    sys.exit(main())
