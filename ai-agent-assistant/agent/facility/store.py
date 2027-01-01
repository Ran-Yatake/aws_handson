"""データの読み書き。手元用（メモリ）と DynamoDB 用の 2 つを、同じ使い方にそろえる。"""
import copy
import json
import threading
from decimal import Decimal

from . import seed
from .settings import SLOT_MINUTES


class Conflict(Exception):
    """承認を実行できなかった（枠が埋まった・在庫が足りない・もう処理済みなど）"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def to_minutes(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:])


def slot_times(start: str, end: str) -> list:
    """14:00〜15:00 → ["14:00", "14:30"]"""
    return [f"{m // 60:02d}:{m % 60:02d}" for m in range(to_minutes(start), to_minutes(end), SLOT_MINUTES)]


class MemoryStore:
    """手元の練習用。プログラムを終えると、中身は消える。"""

    def __init__(self, base_date, subs: dict, inject: bool = False):
        self._lock = threading.Lock()
        self.rooms = {r["roomId"]: dict(r) for r in seed.ROOMS}
        self.items = {i["itemId"]: i for i in seed.items(inject)}
        self.reservations, self.slots, self.loans, self.approvals, self.usage = {}, {}, {}, {}, {}
        for r in seed.reservations(base_date, subs):
            self._put_reservation(r)

    def _put_reservation(self, r: dict) -> None:
        self.reservations[r["reservationId"]] = r
        for t in slot_times(r["start"], r["end"]):
            self.slots[(r["roomId"], r["date"], t)] = {"reservationId": r["reservationId"], "ownerSub": r["ownerSub"]}

    # ---- 読む ----
    def list_rooms(self) -> list:
        return sorted(copy.deepcopy(list(self.rooms.values())), key=lambda r: r["roomId"])

    def list_items(self) -> list:
        return sorted(copy.deepcopy(list(self.items.values())), key=lambda i: i["itemId"])

    def get_slots(self, room_id: str, day: str) -> dict:
        return {t: dict(v) for (room, d, t), v in self.slots.items() if (room, d) == (room_id, day)}

    def reservations_of(self, sub: str) -> list:
        rows = [dict(r) for r in self.reservations.values() if r["ownerSub"] == sub]
        return sorted(rows, key=lambda r: (r["date"], r["start"]))

    def get_reservation(self, rid: str):
        return copy.deepcopy(self.reservations.get(rid))

    # ---- 承認待ち ----
    def put_approval(self, a: dict) -> None:
        with self._lock:
            if a["approvalId"] in self.approvals:
                raise Conflict("DUPLICATE")
            self.approvals[a["approvalId"]] = copy.deepcopy(a)

    def get_approval(self, aid: str):
        return copy.deepcopy(self.approvals.get(aid))

    def list_approvals(self, keys: list) -> list:
        rows = [copy.deepcopy(a) for a in self.approvals.values() if a["approverKey"] in keys]
        return sorted(rows, key=lambda a: a["createdAt"])

    def close_approval(self, aid: str, status: str, by: str) -> None:
        with self._lock:
            a = self.approvals[aid]
            if a["status"] != "PENDING":
                raise Conflict("NOT_PENDING")
            a.update(status=status, closedBy=by)

    def execute(self, a: dict, result_id: str, by: str, now: int) -> None:
        """「承認待ち → 実行済み」と、実際の変更を、まとめて 1 回で行う。"""
        with self._lock:
            current = self.approvals[a["approvalId"]]
            if current["status"] != "PENDING" or current["expiresAt"] <= now:
                raise Conflict("NOT_PENDING")
            p = a["params"]
            if a["kind"] == "room_booking":
                if any((p["roomId"], p["date"], t) in self.slots for t in slot_times(p["start"], p["end"])):
                    raise Conflict("SLOT_TAKEN")
                self._put_reservation({**p, "reservationId": result_id, "ownerSub": a["ownerSub"]})
            elif a["kind"] == "cancel_reservation":
                r = self.reservations.pop(p["reservationId"], None)
                if r is None:
                    raise Conflict("RESERVATION_GONE")
                for t in slot_times(r["start"], r["end"]):
                    self.slots.pop((r["roomId"], r["date"], t), None)
            elif a["kind"] == "equipment_checkout":
                item = self.items[p["itemId"]]
                if item["available"] < p["quantity"]:
                    raise Conflict("OUT_OF_STOCK")
                item["available"] -= p["quantity"]
                self.loans[result_id] = {**p, "loanId": result_id, "ownerSub": a["ownerSub"]}
            current.update(status="DONE", resultId=result_id, closedBy=by)

    # ---- 使ったトークン ----
    def get_usage(self, sub: str, day: str) -> int:
        return self.usage.get((sub, day), 0)

    def add_usage(self, sub: str, day: str, tokens: int) -> int:
        with self._lock:
            self.usage[(sub, day)] = self.usage.get((sub, day), 0) + tokens
            return self.usage[(sub, day)]


def _plain(value):
    """DynamoDB の Decimal を int に戻す"""
    if isinstance(value, Decimal):
        return int(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


class DynamoStore:
    """AWS 用。3 つの表を使う（表の形は 05 章）。"""

    def __init__(self, data_table: str, approvals_table: str, usage_table: str = "", session=None):
        import boto3

        resource = (session or boto3.Session()).resource("dynamodb")
        self.data = resource.Table(data_table)
        self.approvals = resource.Table(approvals_table)
        self.usage = resource.Table(usage_table) if usage_table else None
        self.client = resource.meta.client

    def _query(self, table, **kwargs) -> list:
        rows = []
        while True:
            page = table.query(**kwargs)
            rows += [_plain(i) for i in page["Items"]]
            if "LastEvaluatedKey" not in page:
                return rows
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def _by_pk(self, pk: str) -> list:
        from boto3.dynamodb.conditions import Key

        return self._query(self.data, KeyConditionExpression=Key("pk").eq(pk))

    # ---- 読む ----
    def list_rooms(self) -> list:
        return self._by_pk("ROOM")

    def list_items(self) -> list:
        return self._by_pk("ITEM")

    def get_slots(self, room_id: str, day: str) -> dict:
        return {r["sk"]: {"reservationId": r["reservationId"], "ownerSub": r["slotOwner"]}
                for r in self._by_pk(f"SLOT#{room_id}#{day}")}

    def reservations_of(self, sub: str) -> list:
        from boto3.dynamodb.conditions import Key

        return self._query(self.data, IndexName="byOwner", KeyConditionExpression=Key("ownerSub").eq(sub))

    def get_reservation(self, rid: str):
        return _plain(self.data.get_item(Key={"pk": f"RES#{rid}", "sk": "META"}).get("Item"))

    # ---- 承認待ち ----
    def put_approval(self, a: dict) -> None:
        # 同じ番号の承認待ちを、上書きしない
        try:
            self.approvals.put_item(
                Item={**a, "params": json.dumps(a["params"], ensure_ascii=False)},
                ConditionExpression="attribute_not_exists(approvalId)",
            )
        except self.client.exceptions.ConditionalCheckFailedException:
            raise Conflict("DUPLICATE") from None

    @staticmethod
    def _approval(row):
        return {**_plain(row), "params": json.loads(row["params"])} if row else None

    def get_approval(self, aid: str):
        return self._approval(self.approvals.get_item(Key={"approvalId": aid}, ConsistentRead=True).get("Item"))

    def list_approvals(self, keys: list) -> list:
        from boto3.dynamodb.conditions import Key

        rows = []
        for k in keys:
            rows += self._query(self.approvals, IndexName="byApprover", KeyConditionExpression=Key("approverKey").eq(k))
        return [self._approval(r) for r in rows]

    def close_approval(self, aid: str, status: str, by: str) -> None:
        try:
            self.approvals.update_item(
                Key={"approvalId": aid},
                UpdateExpression="SET #s = :new, closedBy = :by",
                ConditionExpression="#s = :pending",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":new": status, ":pending": "PENDING", ":by": by},
            )
        except self.client.exceptions.ConditionalCheckFailedException:
            raise Conflict("NOT_PENDING") from None

    def execute(self, a: dict, result_id: str, by: str, now: int) -> None:
        """「承認待ち → 実行済み」と、実際の変更を、1 つのトランザクションで行う。"""
        p, name = a["params"], self.data.name
        # 先頭は必ず「承認待ちのときだけ、実行済みにする」。2 回目の実行は、ここで失敗する
        ops = [{"Update": {
            "TableName": self.approvals.name,
            "Key": {"approvalId": a["approvalId"]},
            "UpdateExpression": "SET #s = :done, resultId = :rid, closedBy = :by",
            "ConditionExpression": "#s = :pending AND expiresAt > :now",
            "ExpressionAttributeNames": {"#s": "status"},
            "ExpressionAttributeValues": {":done": "DONE", ":pending": "PENDING", ":rid": result_id, ":by": by, ":now": now},
        }}]
        if a["kind"] == "room_booking":
            why = "SLOT_TAKEN"
            for t in slot_times(p["start"], p["end"]):
                ops.append({"Put": {
                    "TableName": name,
                    "Item": {"pk": f"SLOT#{p['roomId']}#{p['date']}", "sk": t, "reservationId": result_id, "slotOwner": a["ownerSub"]},
                    "ConditionExpression": "attribute_not_exists(pk)",
                }})
            ops.append({"Put": {"TableName": name, "Item": reservation_row({**p, "reservationId": result_id, "ownerSub": a["ownerSub"]})}})
        elif a["kind"] == "cancel_reservation":
            why = "RESERVATION_GONE"
            r = self.get_reservation(p["reservationId"])
            if r is None:
                raise Conflict(why)
            ops.append({"Delete": {"TableName": name, "Key": {"pk": r["pk"], "sk": r["sk"]}, "ConditionExpression": "attribute_exists(pk)"}})
            for t in slot_times(r["start"], r["end"]):
                ops.append({"Delete": {"TableName": name, "Key": {"pk": f"SLOT#{r['roomId']}#{r['date']}", "sk": t}}})
        else:
            why = "OUT_OF_STOCK"
            ops.append({"Update": {
                "TableName": name,
                "Key": {"pk": "ITEM", "sk": p["itemId"]},
                "UpdateExpression": "SET available = available - :q",
                "ConditionExpression": "available >= :q",
                "ExpressionAttributeValues": {":q": p["quantity"]},
            }})
            ops.append({"Put": {"TableName": name, "Item": {"pk": f"LOAN#{result_id}", "sk": "META", **p, "loanId": result_id, "loanOwner": a["ownerSub"]}}})
        try:
            self.client.transact_write_items(TransactItems=ops)
        except self.client.exceptions.TransactionCanceledException as e:
            reasons = [r.get("Code") for r in e.response.get("CancellationReasons", [])]
            if reasons and reasons[0] == "ConditionalCheckFailed":
                raise Conflict("NOT_PENDING") from None
            if "ConditionalCheckFailed" in reasons:
                raise Conflict(why) from None
            raise  # 混み合いなどの、一時的な失敗

    # ---- 使ったトークン ----
    def get_usage(self, sub: str, day: str) -> int:
        row = self.usage.get_item(Key={"usageKey": f"{sub}#{day}"}).get("Item")
        return int(row["tokens"]) if row else 0

    def add_usage(self, sub: str, day: str, tokens: int) -> int:
        import time

        row = self.usage.update_item(
            Key={"usageKey": f"{sub}#{day}"},
            UpdateExpression="ADD tokens :n SET expireAt = if_not_exists(expireAt, :ttl)",
            ExpressionAttributeValues={":n": tokens, ":ttl": int(time.time()) + 7 * 86400},
            ReturnValues="UPDATED_NEW",
        )
        return int(row["Attributes"]["tokens"])


def reservation_row(r: dict) -> dict:
    return {"pk": f"RES#{r['reservationId']}", "sk": "META", "startAt": f"{r['date']}T{r['start']}", **r}


def seed_rows(reservation_list: list, item_list: list) -> list:
    """最初のデータを、DynamoDB の行の形にする（tools/seed_data.py が使う）"""
    rows = [{"pk": "ROOM", "sk": r["roomId"], **r} for r in seed.ROOMS]
    rows += [{"pk": "ITEM", "sk": i["itemId"], **i} for i in item_list]
    for r in reservation_list:
        rows.append(reservation_row(r))
        rows += [{"pk": f"SLOT#{r['roomId']}#{r['date']}", "sk": t, "reservationId": r["reservationId"], "slotOwner": r["ownerSub"]}
                 for t in slot_times(r["start"], r["end"])]
    return rows
