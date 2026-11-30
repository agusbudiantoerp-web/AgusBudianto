import unittest

from core.dashboard import build_dashboard_summary


class UnifiedDashboardSummaryTests(unittest.TestCase):
    def test_summarizes_signals_and_latest_market_bar_with_exact_instrument_join(self):
        datasets = [
            {"source_id": "idx_terminal", "resource": "instruments", "data_status": "historical",
             "records": [{"instrument_id": "IDX:BBCA", "ticker": "BBCA"}]},
            {"source_id": "ai_equity_research", "resource": "research/signals", "data_status": "snapshot",
             "records": [
                 {"signal_id": "s1", "instrument_id": "IDX:BBCA", "direction": "buy", "score": "80"},
                 {"signal_id": "s2", "instrument_id": "IDX:BBCA", "direction": "hold", "score": "60"},
             ]},
            {"source_id": "idx_terminal", "resource": "market-bars", "data_status": "historical",
             "records": [
                 {"instrument_id": "IDX:BBCA", "timestamp": "2026-11-28T09:00:00+00:00",
                  "close": "9000", "currency": "IDR", "data_status": "historical", "source": "idx_terminal"},
                 {"instrument_id": "IDX:BBCA", "timestamp": "2026-11-29T09:00:00+00:00",
                  "close": "9100", "currency": "IDR", "data_status": "historical", "source": "idx_terminal"},
             ]},
        ]
        result = build_dashboard_summary(datasets)
        self.assertEqual(result["signal_count"], 2)
        self.assertEqual(result["signal_direction_counts"], {"buy": 1, "hold": 1})
        self.assertEqual(result["average_signal_score"], "70")
        self.assertEqual(result["latest_market_marks"][0]["ticker"], "BBCA")
        self.assertEqual(result["latest_market_marks"][0]["close"], "9100")
        self.assertEqual(result["source_count"], 2)

    def test_keeps_portfolio_exposure_separate_by_currency_and_does_not_call_it_nav(self):
        datasets = [{
            "source_id": "tsfa_master_v15", "resource": "portfolios/positions",
            "data_status": "historical", "records": [
                {"portfolio_id": "P1", "currency": "IDR", "quantity": "2", "cost_basis": "100"},
                {"portfolio_id": "P1", "currency": "USD", "quantity": "3", "cost_basis": "10"},
            ],
        }]
        result = build_dashboard_summary(datasets)
        self.assertEqual(len(result["portfolio_cost_basis_exposure"]), 2)
        self.assertIn("not market value or NAV", result["limitations"][1])

    def test_empty_dashboard_is_safe(self):
        result = build_dashboard_summary([])
        self.assertEqual(result["record_count"], 0)
        self.assertEqual(result["average_signal_score"], None)
        self.assertEqual(result["latest_market_marks"], [])


if __name__ == "__main__":
    unittest.main()
