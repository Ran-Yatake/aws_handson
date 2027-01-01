"""trail_report.py のテスト（AWS には接続しない）。"""
import contextlib
import gzip
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import trail_report as tr  # noqa: E402

LOGS = tr.ORG_FILE.parent / "sample-logs"


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = tr.main([str(a) for a in args])
    return code, out.getvalue()


class TrailReportTest(unittest.TestCase):
    def test_summary(self):
        code, out = run(LOGS)
        self.assertEqual(code, 0)
        self.assertIn("イベント 15 件、アカウント 3 個", out)
        self.assertIn("Developer / aoi", out)

    def test_watch_and_denied(self):
        self.assertIn("7 件", run(LOGS, "--watch")[1])
        out = run(LOGS, "--denied")[1]
        self.assertIn("4 件", out)
        self.assertIn("SCP の Deny", out)
        self.assertIn("ID ベースのポリシーに Allow がない", out)

    def test_event_ignores_case(self):
        out = run(LOGS, "--event", "deletetable")[1]
        self.assertIn("stock-items", out)
        self.assertIn("1 件", out)

    def test_reads_gz_and_skips_digest(self):
        record = {
            "userIdentity": {"type": "Root", "accountId": "444455556666"},
            "eventTime": "2026-12-01T00:00:00Z", "eventName": "ConsoleLogin", "recipientAccountId": "444455556666",
        }
        with tempfile.TemporaryDirectory() as d:
            for name in ("CloudTrail", "CloudTrail-Digest"):
                folder = Path(d) / name
                folder.mkdir()
                (folder / "a.json.gz").write_bytes(gzip.compress(json.dumps({"Records": [record]}).encode()))
            self.assertEqual(len(list(tr.read_records(Path(d)))), 1)
            self.assertIn("ルートユーザーが使われた", run(d, "--watch")[1])

    def test_console_switch_role_is_watched(self):
        def event(role):
            return {
                "eventName": "SwitchRole", "eventSource": "signin.amazonaws.com", "requestParameters": None,
                "userIdentity": {
                    "type": "AssumedRole", "accountId": "444455556666",
                    "arn": f"arn:aws:sts::444455556666:assumed-role/{role}/breakglass-1",
                },
            }
        self.assertEqual(tr.watch_reason(event("OrganizationAccountAccessRole")), "強い権限のロールに切り替えた")
        self.assertIsNone(tr.watch_reason(event("ReadOnly")))

    def test_empty_folder(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run(d)[0], 1)


if __name__ == "__main__":
    unittest.main()
