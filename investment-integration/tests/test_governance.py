import unittest
from datetime import datetime, timezone

from core.governance import GovernanceError, evaluate_data_governance


class GovernanceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 30, 9, 0, tzinfo=timezone.utc)
        self.snapshot = {"holdings": [{
            "ticker": "BBCA", "data_status": "snapshot",
            "price_as_of": "2026-11-30T08:00:00Z", "price_source": "approved-feed",
        }]}

    def test_fresh_snapshot_is_analytically_ready(self):
        result = evaluate_data_governance(self.snapshot, now=self.now)
        self.assertEqual(result["status"], "ANALYTICS_READY")
        self.assertEqual(result["finding_count"], 0)

    def test_simulated_mark_blocks_readiness(self):
        snapshot = {"holdings": [{**self.snapshot["holdings"][0], "data_status": "simulated"}]}
        result = evaluate_data_governance(snapshot, now=self.now)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["findings"][0]["code"], "SIMULATED_MARK")

    def test_unknown_data_status_blocks_readiness(self):
        snapshot = {"holdings": [{**self.snapshot["holdings"][0], "data_status": "probably_live"}]}
        result = evaluate_data_governance(snapshot, now=self.now)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["findings"][0]["code"], "UNKNOWN_DATA_STATUS")

    def test_stale_mark_requires_review(self):
        snapshot = {"holdings": [{**self.snapshot["holdings"][0], "price_as_of": "2026-11-20T08:00:00Z"}]}
        result = evaluate_data_governance(snapshot, now=self.now)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["findings"][0]["code"], "STALE_MARK")

    def test_risk_limit_breach_blocks_readiness(self):
        result = evaluate_data_governance(self.snapshot, risk_limits={"breach_count": 2}, now=self.now)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("RISK_LIMIT_BREACH", [item["code"] for item in result["findings"]])

    def test_missing_provenance_blocks_readiness(self):
        result = evaluate_data_governance({"holdings": [{"ticker": "BBRI"}]}, now=self.now)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["findings"][0]["code"], "MISSING_PROVENANCE")

    def test_invalid_snapshot_shapes_are_rejected(self):
        for snapshot in ([], {"holdings": {}}, {"holdings": [None]}):
            with self.subTest(snapshot=snapshot), self.assertRaises(GovernanceError):
                evaluate_data_governance(snapshot, now=self.now)

    def test_invalid_risk_breach_count_is_rejected(self):
        for count in (-1, 1.5, "not-a-number", True):
            with self.subTest(count=count), self.assertRaises(GovernanceError):
                evaluate_data_governance(self.snapshot, risk_limits={"breach_count": count}, now=self.now)

    def test_same_finding_code_is_reported_for_each_ticker(self):
        snapshot = {"holdings": [
            {**self.snapshot["holdings"][0], "ticker": "BBCA", "data_status": "unknown"},
            {**self.snapshot["holdings"][0], "ticker": "BBRI", "data_status": "unknown"},
        ]}
        result = evaluate_data_governance(snapshot, now=self.now)
        self.assertEqual(result["block_count"], 2)
        self.assertEqual({item["detail"].split(":")[0] for item in result["findings"]}, {"BBCA", "BBRI"})

    def test_mark_age_must_be_non_negative_integer(self):
        for age in (-1, 1.5, True):
            with self.subTest(age=age), self.assertRaises(GovernanceError):
                evaluate_data_governance(self.snapshot, now=self.now, max_mark_age_days=age)

    def test_naive_assessment_time_is_rejected(self):
        with self.assertRaises(GovernanceError):
            evaluate_data_governance(self.snapshot, now=datetime(2026, 11, 30))


if __name__ == "__main__":
    unittest.main()
