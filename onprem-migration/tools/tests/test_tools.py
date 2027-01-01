"""PC で使う道具のテスト。moto とまねのクライアントを使い、AWS にはつながない

  python -B -m unittest discover -s tools/tests
"""
import contextlib
import io
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
os.environ.update(AWS_ACCESS_KEY_ID="testing", AWS_SECRET_ACCESS_KEY="testing", AWS_DEFAULT_REGION="ap-northeast-1", AWS_EC2_METADATA_DISABLED="true")
os.environ.pop("AWS_PROFILE", None)

import boto3
from botocore.exceptions import ClientError, LoginRefreshRequired, UnauthorizedSSOTokenError
from moto import mock_aws

import common
import connect
import dms
import leftovers

CERT = "-----BEGIN CERTIFICATE-----\r\nAAAA\r\n-----END CERTIFICATE-----\r\n"


def quiet(function, *args, **kwargs):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        result = function(*args, **kwargs)
    return result, buffer.getvalue()


class ToolsTest(unittest.TestCase):
    def test_connect_commands(self):
        web = connect.command("web", "i-0123456789abcdef0")
        self.assertIn("host=orders.asagiri.internal,portNumber=80,localPortNumber=8080", web)
        self.assertNotIn("--parameters", connect.command("old", "i-0123456789abcdef0"))
        self.assertEqual(connect.command("old", "i-1", "handson")[-2:], ["--profile", "handson"])

    @mock_aws
    def test_certs(self):
        ssm = boto3.client("ssm")
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)
            with self.assertRaises(SystemExit):
                dms.save_certs(ssm, folder, lambda _: CERT)
            ssm.put_parameter(Name="/onprem-migration/source/ca-cert", Value=CERT, Type="String")
            quiet(dms.save_certs, ssm, folder, lambda _: CERT)
            self.assertEqual((folder / "rds-ca.crt").read_bytes(), CERT.replace("\r\n", "\n").encode())
            with self.assertRaises(SystemExit):
                dms.save_certs(ssm, folder, lambda _: "<html>error</html>")

    def test_guarded_explains_expired_sign_in(self):
        for error in (LoginRefreshRequired, UnauthorizedSSOTokenError):
            with self.subTest(error.__name__), self.assertRaises(SystemExit) as caught:
                common.guarded(mock.Mock(side_effect=error()))
            self.assertIn("サインインし直して", str(caught.exception))

    def test_start_type(self):
        self.assertEqual(dms.start_type({"Status": "ready"}), "start-replication")
        self.assertEqual(dms.start_type({"Status": "stopped"}), "resume-processing")
        with self.assertRaises(SystemExit):
            dms.start_type({"Status": "running"})

    def test_foreign_keys_off(self):
        self.assertTrue(dms.foreign_keys_off({"ExtraConnectionAttributes": "Initstmt=SET FOREIGN_KEY_CHECKS=0;"}))
        self.assertFalse(dms.foreign_keys_off({"ExtraConnectionAttributes": ""}))
        self.assertFalse(dms.foreign_keys_off({}))
        self.assertTrue(dms.foreign_keys_off({"MySQLSettings": {"AfterConnectScript": "SET FOREIGN_KEY_CHECKS=0"}}))

    def fake_dms(self, status, attributes):
        """エンドポイントの設定を覚えている、DMS のまね"""
        fake, endpoint = mock.Mock(), {"EndpointArn": "target", "ExtraConnectionAttributes": attributes}
        fake.describe_replication_tasks.return_value = {"ReplicationTasks": [{"Status": status, "ReplicationTaskArn": "task"}]}
        fake.describe_endpoints.return_value = {"Endpoints": [endpoint]}
        fake.modify_endpoint.side_effect = lambda EndpointArn, ExtraConnectionAttributes: endpoint.update(ExtraConnectionAttributes=ExtraConnectionAttributes)
        return fake

    def test_keys_and_start(self):
        fake = self.fake_dms("stopped", dms.KEYS_OFF)
        with self.assertRaises(SystemExit):  # 外し忘れたまま再開させない
            dms.start(fake)
        quiet(dms.set_foreign_keys, fake, on=True)
        quiet(dms.start, fake)
        self.assertEqual(fake.start_replication_task.call_args.kwargs["StartReplicationTaskType"], "resume-processing")
        with self.assertRaises(SystemExit):  # 休ませないまま、フルロードをやり直させない
            dms.start(fake, reload=True)
        quiet(dms.set_foreign_keys, fake, on=False)
        quiet(dms.start, fake, reload=True)
        self.assertEqual(fake.start_replication_task.call_args.kwargs["StartReplicationTaskType"], "reload-target")
        self.assertEqual(fake.start_replication_task.call_count, 2)

    def test_keys_are_not_changed_while_running(self):
        fake = self.fake_dms("running", "")
        with self.assertRaises(SystemExit):
            dms.set_foreign_keys(fake, on=False)
        fake.modify_endpoint.assert_not_called()

    def test_connection_test_waits_for_result(self):
        fake = mock.Mock()
        fake.describe_connections.side_effect = [
            {"Connections": [{"Status": "testing"}]}, {"Connections": [{"Status": "successful"}]},
            {"Connections": [{"Status": "failed", "LastFailureMessage": "access denied"}]},
        ]
        keys = ("ReplicationInstanceArn", "SourceEndpointArn", "TargetEndpointArn")
        code, text = quiet(dms.test, fake, {k: k for k in keys}, lambda _: None)
        self.assertEqual(code, 1)
        self.assertIn("○ 移行元", text)
        self.assertIn("access denied", text)

    def test_status(self):
        fake, cloudwatch = mock.Mock(), mock.Mock()
        fake.describe_replication_tasks.return_value = {"ReplicationTasks": [{"Status": "running", "ReplicationTaskArn": "arn:aws:dms:ap-northeast-1:123456789012:task:ABC"}]}
        fake.describe_endpoints.return_value = {"Endpoints": [{}]}
        fake.get_paginator.return_value.paginate.return_value = [{"TableStatistics": [
            {"TableName": "orders", "TableState": "Table completed", "FullLoadRows": 3000, "Inserts": 5, "Updates": 2, "Deletes": 1, "ValidationState": "Validated"}]}]
        cloudwatch.get_metric_statistics.return_value = {"Datapoints": []}
        _, text = quiet(dms.status, fake, cloudwatch)
        self.assertIn("効いている", text)
        self.assertIn("まだ値がありません", text)
        self.assertIn("Validated", text)
        names = {d["Name"]: d["Value"] for d in cloudwatch.get_metric_statistics.call_args.kwargs["Dimensions"]}
        self.assertEqual(names["ReplicationTaskIdentifier"], "ABC")

    def test_leftovers_separates_unknown(self):
        def denied():
            raise ClientError({"Error": {"Code": "AccessDenied", "Message": "no"}}, "List")
        lines = []
        result = leftovers.report([("A", lambda: [], ""), ("B", denied, ""), ("C", lambda: ["x"], "補足")], lines.append)
        self.assertEqual(result, (1, 1))
        self.assertTrue(any("調べられませんでした" in line for line in lines))
        self.assertFalse(any("すべて片付いています" in line for line in lines))

    @mock_aws
    def test_leftovers_on_empty_and_used_account(self):
        sess = common.session()
        items = [i for i in leftovers.checks(sess) if not i[0].startswith("DMS の")]  # moto は DMS の一覧に対応が少ない
        (left, unknown), text = quiet(leftovers.report, items)
        self.assertEqual((left, unknown), (0, 0), text)
        boto3.client("s3").create_bucket(Bucket="onprem-migration-files-123456789012-ap-northeast-1", CreateBucketConfiguration={"LocationConstraint": "ap-northeast-1"})
        boto3.client("ssm").put_parameter(Name="/onprem-migration/source/ca-cert", Value="x", Type="String")
        boto3.client("secretsmanager").create_secret(Name="onprem-migration/app-db", SecretString="{}")
        (left, unknown), text = quiet(leftovers.report, items)
        self.assertEqual((left, unknown), (3, 0), text)

    @mock_aws
    def test_outputs_explains_missing_stack(self):
        with self.assertRaises(SystemExit) as caught:
            common.outputs(common.session(), "Aws")
        self.assertIn("まだありません", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
