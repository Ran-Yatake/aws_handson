"""policy_lab.py のテスト（AWS には接続しない）。

使い方（tools フォルダーで）:
  python -m unittest discover -s tests
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import policy_lab as lab  # noqa: E402

ORG = json.loads((lab.LAB_DIR / "organization.json").read_text(encoding="utf-8"))
SCENARIOS = json.loads((lab.LAB_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
LOAD = lab.make_loader()


def policy(effect="Allow", action="*", resource="*", **more):
    return {"Version": "2012-10-17", "Statement": [{"Effect": effect, "Action": action, "Resource": resource, **more}]}


def judge(scenario, extra=None, override=None):
    """extra に、テストのためだけのポリシーを名前つきで渡せる。"""
    def load(name):
        return (extra or {}).get(name) or LOAD(name)
    return lab.evaluate(scenario, lab.Organization(ORG, override), load)


def request(**more):
    base = {
        "principal": {"type": "role", "account": "dev", "name": "Tester", "identity": ["admin"]},
        "action": "s3:GetObject",
        "resource": "arn:aws:s3:::bucket-example/a.txt",
        "resourceAccount": "dev",
    }
    base.update(more)
    return base


class ScenarioTest(unittest.TestCase):
    def test_all_scenarios_match_expected(self):
        for sc in SCENARIOS:
            with self.subTest(sc["id"]):
                self.assertEqual(judge(sc, override=sc.get("override")).allowed, sc["expected"] == "allow")

    def test_scenario_ids_are_unique(self):
        ids = [s["id"] for s in SCENARIOS]
        self.assertEqual(len(ids), len(set(ids)))


class ConditionTest(unittest.TestCase):
    def check(self, condition, context, want):
        self.assertEqual(lab.condition_match(condition, context), want, condition)

    def test_string_operators(self):
        self.check({"StringEquals": {"k": ["a", "b"]}}, {"k": "b"}, True)
        self.check({"StringEquals": {"k": "a"}}, {"k": "A"}, False)
        self.check({"StringEqualsIgnoreCase": {"k": "a"}}, {"k": "A"}, True)
        self.check({"StringLike": {"k": "t3.*"}}, {"k": "t3.micro"}, True)
        self.check({"StringNotLike": {"k": ["*.micro", "*.small"]}}, {"k": "m7i.large"}, True)
        self.check({"StringNotLike": {"k": ["*.micro", "*.small"]}}, {"k": "t3.small"}, False)

    def test_missing_key(self):
        self.check({"StringEquals": {"k": "a"}}, {}, False)
        self.check({"StringNotEquals": {"k": "a"}}, {}, True)
        self.check({"Bool": {"k": "true"}}, {}, False)
        self.check({"BoolIfExists": {"k": "true"}}, {}, True)
        self.check({"ForAllValues:StringEquals": {"k": "a"}}, {}, True)
        self.check({"ForAnyValue:StringEquals": {"k": "a"}}, {}, False)
        self.check({"Null": {"k": "true"}}, {}, True)
        self.check({"Null": {"k": "false"}}, {}, False)

    def test_key_name_ignores_case(self):
        self.check({"StringEquals": {"AWS:PrincipalArn": "x"}}, {"aws:principalarn": "x"}, True)

    def test_all_conditions_are_and(self):
        cond = {"StringEquals": {"a": "1"}, "Bool": {"b": "true"}}
        self.check(cond, {"a": "1", "b": "true"}, True)
        self.check(cond, {"a": "1", "b": "false"}, False)

    def test_numbers_and_ip(self):
        self.check({"NumericLessThan": {"k": "10"}}, {"k": "9"}, True)
        self.check({"IpAddress": {"k": "203.0.113.0/24"}}, {"k": "203.0.113.9"}, True)
        self.check({"NotIpAddress": {"k": "203.0.113.0/24"}}, {"k": "203.0.113.9"}, False)

    def test_multi_values(self):
        self.check({"ForAllValues:StringEquals": {"k": ["a", "b"]}}, {"k": ["a", "c"]}, False)
        self.check({"ForAnyValue:StringEquals": {"k": ["a", "b"]}}, {"k": ["a", "c"]}, True)
        with self.assertRaises(lab.UnsupportedPolicy):
            lab.condition_match({"StringEquals": {"k": "a"}}, {"k": ["a", "b"]})

    def test_unknown_operator_stops(self):
        with self.assertRaises(lab.UnsupportedPolicy):
            lab.condition_match({"DateGreaterThan": {"k": "2026-01-01"}}, {"k": "2026-12-31"})
        with self.assertRaises(lab.UnsupportedPolicy):
            lab.condition_match({"StringEquals": {"k": "${aws:username}"}}, {"k": "aoi"})


class MatchTest(unittest.TestCase):
    def test_action_ignores_case(self):
        self.assertTrue(lab.action_match("S3:get*", "s3:GetObject"))
        self.assertFalse(lab.action_match("s3:Get*", "s3:PutObject"))

    def test_arn_star_stays_in_its_part(self):
        self.assertTrue(lab.arn_match("arn:aws:ec2:*:*:instance/*", "arn:aws:ec2:ap-northeast-1:444455556666:instance/i-1"))
        self.assertFalse(lab.arn_match("arn:aws:ec2:*:*:instance/*", "arn:aws:ec2:ap-northeast-1:444455556666:subnet/s-1"))
        self.assertFalse(lab.arn_match("arn:aws:s3:::bucket-example/*", "*"))
        with self.assertRaises(lab.UnsupportedPolicy):
            lab.arn_match("arn:aws:*:instance/*", "arn:aws:ec2:ap-northeast-1:444455556666:instance/i-1")


class LayerTest(unittest.TestCase):
    def test_same_account_role_named_in_resource_policy(self):
        sc = request(principal={"type": "role", "account": "dev", "name": "Tester", "identity": []}, resourcePolicy="rp")
        rp = policy(Principal={"AWS": "arn:aws:iam::444455556666:role/Tester"})
        self.assertTrue(judge(sc, {"rp": rp}).allowed)
        # ロールを名指ししたときは、境界の上限は残る
        sc["principal"]["boundary"] = "none"
        self.assertFalse(judge(sc, {"rp": rp, "none": policy(action="logs:*")}).allowed)
        # セッションを名指ししたときは、境界の上限にもかからない
        rp = policy(Principal={"AWS": "arn:aws:sts::444455556666:assumed-role/Tester/demo"})
        self.assertTrue(judge(sc, {"rp": rp, "none": policy(action="logs:*")}).allowed)

    def test_account_principal_is_only_delegation(self):
        sc = request(principal={"type": "role", "account": "dev", "name": "Tester", "identity": []}, resourcePolicy="rp")
        rp = policy(Principal={"AWS": "arn:aws:iam::444455556666:root"})
        self.assertFalse(judge(sc, {"rp": rp}).allowed)

    def test_cross_account_needs_both(self):
        rp = policy(Principal={"AWS": "arn:aws:iam::444455556666:root"})
        sc = request(resourceAccount="prod", resourcePolicy="rp")
        self.assertTrue(judge(sc, {"rp": rp}).allowed)
        sc["principal"]["identity"] = []
        self.assertFalse(judge(sc, {"rp": rp}).allowed)
        self.assertFalse(judge(request(resourceAccount="prod")).allowed)

    def test_explicit_deny_wins_everywhere(self):
        deny = policy(effect="Deny", action="s3:GetObject")
        self.assertFalse(judge(request(), {"admin": deny}).allowed)
        sc = request()
        sc["principal"]["boundary"] = "b"
        self.assertFalse(judge(sc, {"b": deny}).allowed)

    def test_session_policy_limits_role(self):
        sc = request()
        sc["principal"]["sessionPolicy"] = "sp"
        self.assertFalse(judge(sc, {"sp": policy(action="s3:PutObject")}).allowed)
        self.assertTrue(judge(sc, {"sp": policy(action="s3:Get*")}).allowed)

    def test_rcp_does_not_apply_to_management_resources(self):
        sc = request(
            principal={"type": "role", "account": "management", "name": "OrgAdmin", "identity": ["admin"]},
            resourceAccount="management",
            context={"aws:SecureTransport": "false"},
        )
        self.assertTrue(judge(sc).allowed)

    def test_aws_service_passes_rcp(self):
        sc = request(principal={"type": "service", "service": "cloudfront.amazonaws.com"}, resourcePolicy="rp")
        rp = policy(action="s3:GetObject", Principal={"Service": "cloudfront.amazonaws.com"})
        self.assertTrue(judge(sc, {"rp": rp}).allowed)

    def test_member_cannot_leave(self):
        sc = request(action="organizations:LeaveOrganization", resource="*")
        d = judge(sc)
        self.assertFalse(d.allowed)
        self.assertIn("default-org-protection", d.reason)

    def test_same_account_public_principal_is_not_judged(self):
        with self.assertRaises(lab.UnsupportedPolicy):
            judge(request(resourcePolicy="rp"), {"rp": policy(Principal="*")})

    def test_override_does_not_change_original(self):
        lab.Organization(ORG, {"NonProd": {"scp": []}})
        self.assertIn("guard-cost", json.dumps(ORG))


class LintTest(unittest.TestCase):
    def test_real_policies_are_clean(self):
        for kind in ("scp", "rcp", "identity"):
            for path in sorted((lab.POLICY_DIR / kind).glob("*.json")):
                with self.subTest(path.name):
                    problems, size = lab.lint(json.loads(path.read_text(encoding="utf-8")), kind)
                    self.assertLess(size, 5120)
                    self.assertEqual(bool(problems), path.name.startswith("bad-"), problems)

    def test_finds_mistakes(self):
        self.assertTrue(lab.lint(policy(Principal="*"), "scp")[0])
        self.assertTrue(lab.lint(policy(effect="Allow", action="s3:*", Principal="*"), "rcp")[0])
        self.assertTrue(lab.lint(policy(effect="Deny", action="*", Principal="*"), "rcp")[0])
        self.assertTrue(lab.lint(policy(action="s3"), "scp")[0])
        big = {"Version": "2012-10-17", "Statement": [{"Effect": "Deny", "Action": ["s3:" + "A" * 200] * 60, "Resource": "*"}]}
        self.assertTrue(any("上限" in p for p in lab.lint(big, "scp")[0]))

    def test_warns_only_when_the_key_can_be_missing(self):
        def deny(key):
            return {
                "Version": "2012-10-17",
                "Statement": [{"Effect": "Deny", "Action": "ec2:RunInstances", "Resource": "*", "Condition": {"StringNotLike": {key: "x"}}}],
            }

        self.assertTrue(lab.lint(deny("ec2:InstanceType"), "scp")[0])  # サブネットなどには付かない
        self.assertFalse(lab.lint(deny("aws:PrincipalArn"), "scp")[0])  # いつも付いている


if __name__ == "__main__":
    unittest.main()
