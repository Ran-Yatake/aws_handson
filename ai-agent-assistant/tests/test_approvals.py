"""承認のテスト。手元用の入れ物と、DynamoDB（moto があるときだけ）の両方で、同じことを確かめる"""
import contextlib
import io
import json
import os
import unittest
from datetime import timedelta
from unittest import mock

from helpers import NOW, SOUMU, SOUMU_2, STAFF_A, STAFF_B, SUBS, memory_store

from facility import approvals, seed
from facility.store import Conflict, DynamoStore, seed_rows
from facility.tools import Toolbox

try:
    import boto3
    from moto import mock_aws
except ImportError:
    mock_aws = None


class Cases:
    def ask(self, name, user=STAFF_A, **args):
        out = Toolbox(self.store, user, NOW).run(name, args)
        self.assertTrue(out["ok"], out)
        return out["approvalId"]

    def book(self, user=STAFF_A, start="14:00", end="15:00"):
        return self.ask("request_room_booking", user, room_id="room-keyaki", date="2027-01-13", start=start, end=end, title="打ち合わせ")

    def fails(self, code, fn, *args):
        with self.assertRaises(approvals.ApprovalError) as e:
            fn(self.store, *args)
        self.assertEqual(e.exception.code, code)

    def test_booking_runs_once(self):
        aid = self.book()
        first = approvals.approve(self.store, STAFF_A, aid, NOW)
        second = approvals.approve(self.store, STAFF_A, aid, NOW)
        self.assertEqual(first["resultId"], second["resultId"])
        self.assertTrue(second["alreadyDone"])
        self.assertEqual(len(self.store.reservations_of(STAFF_A.sub)), 2)
        self.assertEqual(set(self.store.get_slots("room-keyaki", "2027-01-13")), {"10:00", "10:30", "14:00", "14:30"})

    def test_two_clicks_at_the_same_time(self):
        """読んだときは承認待ちでも、実行の直前に、もう 1 回のほうが済ませていた場合"""
        aid = self.book()
        stale = self.store.get_approval(aid)
        approvals.approve(self.store, STAFF_A, aid, NOW)
        real = self.store.get_approval
        with mock.patch.object(self.store, "get_approval", side_effect=[stale, real(aid)]):
            self.assertTrue(approvals.approve(self.store, STAFF_A, aid, NOW)["alreadyDone"])
        self.assertEqual(len(self.store.reservations_of(STAFF_A.sub)), 2)

    def test_same_room_two_people(self):
        a, b = self.book(STAFF_A), self.book(STAFF_B, "14:30", "15:30")
        approvals.approve(self.store, STAFF_A, a, NOW)
        self.fails("SLOT_TAKEN", approvals.approve, STAFF_B, b, NOW)
        self.assertEqual(self.store.get_approval(b)["status"], "FAILED")
        self.assertNotIn("15:00", self.store.get_slots("room-keyaki", "2027-01-13"))  # 半分だけの予約が残らない
        self.fails("FAILED", approvals.approve, STAFF_B, b, NOW)

    def test_expired_rejected_and_strangers(self):
        aid = self.book()
        self.fails("NOT_FOUND", approvals.approve, STAFF_B, aid, NOW)
        self.fails("NOT_FOUND", approvals.reject, STAFF_B, aid, NOW)
        self.fails("NOT_FOUND", approvals.approve, STAFF_A, "apv-none", NOW)
        later = NOW + timedelta(minutes=11)
        self.fails("EXPIRED", approvals.approve, STAFF_A, aid, later)
        self.assertEqual(approvals.list_for(self.store, STAFF_A, later)[0]["status"], "EXPIRED")
        self.assertEqual(approvals.reject(self.store, STAFF_A, aid, NOW)["status"], "REJECTED")
        self.fails("REJECTED", approvals.approve, STAFF_A, aid, NOW)
        self.fails("NOT_PENDING", approvals.reject, STAFF_A, aid, NOW)

    def test_store_also_checks_expiry(self):
        a = self.store.get_approval(self.book())
        with self.assertRaises(Conflict):
            self.store.execute(a, "res-x", STAFF_A.sub, a["expiresAt"])

    def test_cancel(self):
        aid, again = (self.ask("request_cancel_reservation", reservation_id="res-1002") for _ in range(2))
        approvals.approve(self.store, STAFF_A, aid, NOW)
        self.assertEqual(self.store.get_slots("room-icho", "2027-01-13"), {})
        self.assertIsNone(self.store.get_reservation("res-1002"))
        self.fails("RESERVATION_GONE", approvals.approve, STAFF_A, again, NOW)

    def test_rights_are_checked_again_when_approved(self):
        """申請したあとに総務から外れたら、他人の予約は取り消せない"""
        aid = self.ask("request_cancel_reservation", SOUMU, reservation_id="res-1001")
        moved = type(SOUMU)(SOUMU.sub, SOUMU.name, ())
        self.fails("FORBIDDEN", approvals.approve, moved, aid, NOW)
        approvals.approve(self.store, SOUMU, aid, NOW)
        self.assertIsNone(self.store.get_reservation("res-1001"))

    def test_checkout_by_group(self):
        aid = self.ask("request_equipment_checkout", item_id="eq-laptop", quantity=2, return_date="2027-01-20")
        self.fails("NOT_FOUND", approvals.approve, STAFF_A, aid, NOW)
        self.assertEqual([a["approvalId"] for a in approvals.list_for(self.store, SOUMU, NOW)], [aid])
        other = self.ask("request_equipment_checkout", item_id="eq-laptop", quantity=2, return_date="2027-01-20")
        approvals.approve(self.store, SOUMU, aid, NOW + timedelta(hours=3))
        self.fails("OUT_OF_STOCK", approvals.approve, SOUMU, other, NOW)
        mine = self.ask("request_equipment_checkout", SOUMU, item_id="eq-laptop", quantity=1, return_date="2027-01-20")
        self.fails("SELF_APPROVAL", approvals.approve, SOUMU, mine, NOW)
        approvals.approve(self.store, SOUMU_2, mine, NOW)
        left = {i["itemId"]: i["available"] for i in self.store.list_items()}
        self.assertEqual(left["eq-laptop"], 0)

    def test_usage(self):
        self.assertEqual(self.store.get_usage("s", "2027-01-12"), 0)
        self.store.add_usage("s", "2027-01-12", 5)
        self.assertEqual(self.store.add_usage("s", "2027-01-12", 7), 12)
        self.assertEqual(self.store.get_usage("s", "2027-01-12"), 12)


class MemoryApprovalTest(Cases, unittest.TestCase):
    def setUp(self):
        self.store = memory_store()


@unittest.skipUnless(mock_aws, "moto がないので、DynamoDB のテストは省きます（省いて問題ありません）")
class DynamoApprovalTest(Cases, unittest.TestCase):
    def setUp(self):
        env = {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing", "AWS_DEFAULT_REGION": "ap-northeast-1",
               "DATA_TABLE": "data", "APPROVALS_TABLE": "approvals"}
        for patcher in (mock.patch.dict(os.environ, env), mock_aws()):
            patcher.start()
            self.addCleanup(patcher.stop)
        db = boto3.resource("dynamodb")

        def table(name, keys, index=None):
            names = [*keys, *(index[1] if index else [])]
            schema = lambda ks: [{"AttributeName": k, "KeyType": t} for k, t in zip(ks, ("HASH", "RANGE"))]  # noqa: E731
            extra = {"GlobalSecondaryIndexes": [{"IndexName": index[0], "KeySchema": schema(index[1]), "Projection": {"ProjectionType": "ALL"}}]} if index else {}
            db.create_table(TableName=name, BillingMode="PAY_PER_REQUEST", KeySchema=schema(keys),
                            AttributeDefinitions=[{"AttributeName": n, "AttributeType": "N" if n == "createdAt" else "S"} for n in names], **extra)

        table("data", ["pk", "sk"], ("byOwner", ["ownerSub", "startAt"]))
        table("approvals", ["approvalId"], ("byApprover", ["approverKey", "createdAt"]))
        table("usage", ["usageKey"])
        with db.Table("data").batch_writer() as batch:
            for row in seed_rows(seed.reservations(NOW.date(), SUBS), seed.items()):
                batch.put_item(Item=row)
        self.store = DynamoStore("data", "approvals", "usage")

    def test_lambda(self):
        import handler

        handler._store = None
        aid = self.book()

        def call(route, user=STAFF_A, pid=aid):
            claims = {"sub": user.sub, "username": user.name, "cognito:groups": f"[{' '.join(user.groups)}]"}
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                r = handler.handler({"routeKey": route, "pathParameters": {"id": pid} if "{id}" in route else None,
                                     "requestContext": {"authorizer": {"jwt": {"claims": claims}}}}, None)
            self.assertNotIn("打ち合わせ", out.getvalue())
            return r["statusCode"], json.loads(r["body"])

        with mock.patch.object(handler, "datetime") as clock:
            clock.now.return_value = NOW
            self.assertEqual(call("GET /approvals")[1]["approvals"][0]["approvalId"], aid)
            self.assertEqual(call("GET /approvals/{id}", STAFF_B)[0], 404)
            self.assertNotIn("sub-", json.dumps(call("GET /approvals/{id}")[1]))
            self.assertEqual(call("POST /approvals/{id}/approve")[1]["status"], "DONE")
            self.assertTrue(call("POST /approvals/{id}/approve")[1]["alreadyDone"])
            self.assertEqual(call("POST /approvals/{id}/reject")[0], 409)
            self.assertEqual(call("GET /nothing")[0], 404)


if __name__ == "__main__":
    unittest.main()
