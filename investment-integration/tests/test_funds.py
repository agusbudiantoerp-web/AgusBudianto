import unittest

from core.analytics import AnalyticsError
from core.funds import consolidate_fund_exposure


class MultiFundExposureTests(unittest.TestCase):
    def setUp(self):
        self.positions = [
            {"portfolio_id":"FUND-A","instrument_id":"IDX:BBCA","ticker":"BBCA","quantity":"10","cost_basis":"8000","currency":"IDR","sector":"Bank"},
            {"portfolio_id":"FUND-B","instrument_id":"IDX:BBCA","ticker":"BBCA","quantity":"5","cost_basis":"8500","currency":"IDR","sector":"Bank"},
            {"portfolio_id":"FUND-C","instrument_id":"US:MSFT","ticker":"MSFT","quantity":"2","cost_basis":"300","currency":"USD","sector":"Technology"},
        ]
        self.marks = [
            {"instrument_id":"IDX:BBCA","price":"9000","currency":"IDR","as_of":"2026-11-30T08:00:00Z","source":"test-feed","data_status":"snapshot"},
            {"instrument_id":"US:MSFT","price":"400","currency":"USD","as_of":"2026-11-30T08:00:00Z","source":"test-feed","data_status":"snapshot"},
        ]

    def test_funds_and_currency_buckets_are_consolidated_without_fx(self):
        result = consolidate_fund_exposure(self.positions, self.marks)
        self.assertEqual(result["fund_count"], 3)
        self.assertEqual(result["position_count"], 3)
        totals = {row["currency"]: row["market_value"] for row in result["currency_exposure"]}
        self.assertEqual(totals, {"IDR": "135000", "USD": "800"})
        bbca = next(row for row in result["issuer_exposure"] if row["ticker"] == "BBCA")
        self.assertEqual(bbca["market_value"], "135000")
        self.assertEqual(bbca["weight_within_currency_pct"], "100")
        self.assertEqual(result["status"], "calculated_unverified")

    def test_missing_fund_id_is_rejected(self):
        with self.assertRaises(AnalyticsError):
            consolidate_fund_exposure([{"instrument_id":"X"}], self.marks)

    def test_missing_price_mark_is_rejected(self):
        with self.assertRaises(AnalyticsError):
            consolidate_fund_exposure([self.positions[0]], [])

    def test_invalid_mark_row_is_rejected(self):
        with self.assertRaises(AnalyticsError):
            consolidate_fund_exposure([self.positions[0]], [None])

    def test_empty_positions_are_rejected(self):
        with self.assertRaises(AnalyticsError):
            consolidate_fund_exposure([], self.marks)


if __name__ == "__main__":
    unittest.main()
