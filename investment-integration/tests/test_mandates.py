import unittest

from core.analytics import AnalyticsError
from core.mandates import evaluate_fund_mandates


class FundMandateTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "funds": [
                {"fund_id": "F-A", "currency": "IDR", "market_value": "1000", "holdings": [
                    {"ticker": "BBCA", "sector": "Bank", "market_value": "700"},
                    {"ticker": "TLKM", "sector": "Telecom", "market_value": "300"},
                ]},
                {"fund_id": "F-B", "currency": "USD", "market_value": "500", "holdings": [
                    {"ticker": "MSFT", "sector": "Technology", "market_value": "500"},
                ]},
            ]
        }

    def test_fund_specific_issuer_and_sector_breaches(self):
        result = evaluate_fund_mandates(self.report, [
            {"fund_id": "F-A", "limit_type": "issuer", "limit_key": "BBCA", "max_weight_pct": "60"},
            {"fund_id": "F-A", "limit_type": "sector", "limit_key": "Bank", "max_weight_pct": "75"},
            {"fund_id": "F-B", "limit_type": "currency", "limit_key": "USD", "max_weight_pct": "100"},
        ])
        self.assertEqual(result["status"], "BREACH")
        self.assertEqual(result["breach_count"], 1)
        self.assertEqual(result["results"][0]["actual_weight_pct"], "70.0000")
        self.assertEqual(result["results"][0]["status"], "BREACH")
        self.assertEqual(result["results"][1]["status"], "PASS")

    def test_fund_limits_do_not_net_across_funds(self):
        result = evaluate_fund_mandates(self.report, [
            {"fund_id": "F-A", "limit_type": "issuer", "limit_key": "BBCA", "max_weight_pct": "70"},
            {"fund_id": "F-B", "limit_type": "issuer", "limit_key": "MSFT", "max_weight_pct": "100"},
        ])
        self.assertEqual(result["status"], "PASS")

    def test_rejects_unknown_fund_and_duplicate_limits(self):
        for rows in (
            [{"fund_id": "F-C", "limit_type": "issuer", "limit_key": "X", "max_weight_pct": 10}],
            [
                {"fund_id": "F-A", "limit_type": "issuer", "limit_key": "BBCA", "max_weight_pct": 70},
                {"fund_id": "F-A", "limit_type": "issuer", "limit_key": "bbca", "max_weight_pct": 80},
            ],
        ):
            with self.subTest(rows=rows), self.assertRaises(AnalyticsError):
                evaluate_fund_mandates(self.report, rows)

    def test_rejects_invalid_limits(self):
        for value in (-1, 101, float("nan"), float("inf"), True, "abc"):
            with self.subTest(value=value), self.assertRaises(AnalyticsError):
                evaluate_fund_mandates(self.report, [
                    {"fund_id": "F-A", "limit_type": "sector", "limit_key": "Bank", "max_weight_pct": value}
                ])

    def test_rejects_invalid_exposure_report(self):
        for report in ({}, {"funds": [{"fund_id": "F-A", "currency": "IDR", "market_value": "0", "holdings": []}]}):
            with self.subTest(report=report), self.assertRaises(AnalyticsError):
                evaluate_fund_mandates(report, [
                    {"fund_id": "F-A", "limit_type": "currency", "limit_key": "IDR", "max_weight_pct": 100}
                ])


if __name__ == "__main__":
    unittest.main()
