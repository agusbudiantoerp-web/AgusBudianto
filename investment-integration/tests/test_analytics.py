import unittest

from core.analytics import AnalyticsError, calculate_relative_risk, calculate_return_risk, calculate_sector_stress, calculate_unitized_nav, evaluate_portfolio_limits, portfolio_snapshot, reconcile_nav


class AnalyticsTests(unittest.TestCase):
    def test_portfolio_snapshot_values_and_weights(self):
        result = portfolio_snapshot(
            [{"portfolio_id":"FUND-1","instrument_id":"IDX:BBCA","ticker":"BBCA","quantity":"10","cost_basis":"8000","currency":"IDR","sector":"Bank"}],
            [{"instrument_id":"IDX:BBCA","price":"9000","currency":"IDR","as_of":"2026-11-30T15:00:00+07:00","source":"test","data_status":"snapshot"}],
        )
        self.assertEqual(result["market_value"], "90000")
        self.assertEqual(result["unrealized_pnl"], "10000")
        self.assertEqual(result["holdings"][0]["weight_pct"], "100")

    def test_mixed_currency_is_rejected_without_fx(self):
        with self.assertRaises(AnalyticsError):
            portfolio_snapshot(
                [{"portfolio_id":"F","instrument_id":"A","ticker":"A","quantity":1,"cost_basis":1,"currency":"USD"},
                 {"portfolio_id":"F","instrument_id":"B","ticker":"B","quantity":1,"cost_basis":1,"currency":"IDR"}],
                [{"instrument_id":"A","price":1,"currency":"USD","as_of":"2026-11-30T09:00:00Z","source":"test","data_status":"snapshot"},
                 {"instrument_id":"B","price":1,"currency":"IDR","as_of":"2026-11-30T09:00:00Z","source":"test","data_status":"snapshot"}],
            )

    def test_risk_metrics(self):
        result = calculate_return_risk([
            {"date":"2026-01-01","daily_return":0.01},
            {"date":"2026-01-02","daily_return":-0.02},
            {"date":"2026-01-03","daily_return":0.015},
        ])
        self.assertEqual(result["observations"], 3)
        self.assertGreaterEqual(result["max_drawdown"], 0)
        self.assertGreaterEqual(result["historical_cvar_95"], result["historical_var_95"])
        self.assertIn("sortino_ratio", result)
        self.assertIn("calmar_ratio", result)
        self.assertGreaterEqual(result["positive_day_ratio"], 0)
        self.assertLessEqual(result["positive_day_ratio"], 1)
        self.assertLessEqual(result["worst_day"], result["best_day"])

    def test_risk_metrics_reject_invalid_risk_free_rate(self):
        rows = [
            {"date":"2026-01-01","daily_return":0.01},
            {"date":"2026-01-02","daily_return":-0.01},
        ]
        for rate in (float("nan"), float("inf"), -1.0):
            with self.subTest(rate=rate), self.assertRaises(AnalyticsError):
                calculate_return_risk(rows, risk_free_rate_annual=rate)

    def test_nav_bridge(self):
        result = reconcile_nav("1000", [
            {"event_id":"1","event_type":"subscription","amount":"500","currency":"IDR","effective_at":"2026-11-30T09:00:00+07:00","source":"admin"},
            {"event_id":"2","event_type":"redemption","amount":"100","currency":"IDR","effective_at":"2026-11-30T10:00:00+07:00","source":"admin"},
            {"event_id":"3","event_type":"realized_pnl","amount":"50","currency":"IDR","effective_at":"2026-11-30T11:00:00+07:00","source":"ledger"},
            {"event_id":"4","event_type":"expense","amount":"10","currency":"IDR","effective_at":"2026-11-30T12:00:00+07:00","source":"ledger"},
        ])
        self.assertEqual(result["closing_nav"], "1440")
        self.assertEqual(result["reconciliation_status"], "calculated_unverified")

    def test_nav_bridge_rejects_mixed_currency_events(self):
        with self.assertRaisesRegex(AnalyticsError, "one currency"):
            reconcile_nav(1000, [
                {"event_id":"usd","event_type":"income","amount":"10","currency":"USD","effective_at":"2026-11-30T09:00:00Z","source":"ledger"},
                {"event_id":"idr","event_type":"expense","amount":"5","currency":"IDR","effective_at":"2026-11-30T10:00:00Z","source":"ledger"},
            ])

    def test_duplicate_event_rejected(self):
        with self.assertRaises(AnalyticsError):
            reconcile_nav(100, [
                {"event_id":"x","event_type":"income","amount":5,"currency":"IDR","effective_at":"2026-11-30T09:00:00Z","source":"ledger"},
                {"event_id":"x","event_type":"income","amount":5},
            ])

    def test_relative_risk_metrics_align_by_date(self):
        portfolio = [
            {"date":"2026-01-01","daily_return":0.012},
            {"date":"2026-01-02","daily_return":-0.010},
            {"date":"2026-01-03","daily_return":0.020},
        ]
        benchmark = [
            {"date":"2026-01-01","daily_return":0.010},
            {"date":"2026-01-02","daily_return":-0.015},
            {"date":"2026-01-03","daily_return":0.010},
            {"date":"2026-01-04","daily_return":0.005},
        ]
        result = calculate_relative_risk(portfolio, benchmark)
        self.assertEqual(result["observations"], 3)
        self.assertEqual(result["unmatched_benchmark_dates"], 1)
        self.assertGreaterEqual(result["tracking_error"], 0)
        self.assertGreaterEqual(result["r_squared"], 0)
        self.assertLessEqual(result["r_squared"], 1)

    def test_relative_risk_rejects_duplicate_dates(self):
        rows = [{"date":"2026-01-01","daily_return":0.01},{"date":"2026-01-01","daily_return":0.02}]
        with self.assertRaises(AnalyticsError):
            calculate_relative_risk(rows, rows)

    def test_portfolio_limit_breach_detection(self):
        snapshot = {
            "holdings": [{"ticker":"BBCA","weight_pct":"62","data_status":"simulated"}],
            "sectors": [{"sector":"Bank","weight_pct":"62"}],
        }
        risk = {"max_drawdown":0.25,"annualized_volatility":0.35}
        result = evaluate_portfolio_limits(snapshot, risk)
        self.assertEqual(result["status"], "BREACH")
        self.assertEqual(result["breach_count"], 4)
        self.assertEqual(result["warning_count"], 1)

    def test_portfolio_limits_reject_non_positive_thresholds(self):
        with self.assertRaises(AnalyticsError):
            evaluate_portfolio_limits({"holdings":[],"sectors":[]}, max_position_weight_pct=0)

    def test_sector_stress_scenarios(self):
        snapshot = {
            "currency":"IDR",
            "market_value":"1000",
            "holdings":[
                {"ticker":"BANK","sector":"Banks","market_value":"600"},
                {"ticker":"MINE","sector":"Materials","market_value":"400"},
            ],
        }
        result = calculate_sector_stress(snapshot, [
            {"scenario":"Risk-off","sector":"Banks","shock_pct":"-20"},
            {"scenario":"Risk-off","sector":"Materials","shock_pct":"-10"},
            {"scenario":"Commodity-up","sector":"Materials","shock_pct":"25"},
        ])
        self.assertEqual(result["scenario_count"], 2)
        risk_off = result["results"][1]
        self.assertAlmostEqual(float(risk_off["estimated_pnl"]), -160.0)
        self.assertAlmostEqual(float(risk_off["stressed_nav"]), 840.0)

    def test_sector_stress_rejects_invalid_shocks(self):
        snapshot = {"currency":"IDR","market_value":"100","holdings":[{"ticker":"A","sector":"Banks","market_value":"100"}]}
        with self.assertRaises(AnalyticsError):
            calculate_sector_stress(snapshot, [{"scenario":"Crash","sector":"Banks","shock_pct":"-120"}])


    def test_unitized_nav_prices_flows_and_pnl_in_event_order(self):
        events = [
            {"event_id":"01","event_type":"subscription","amount":"100","currency":"IDR","effective_at":"2026-01-01T10:00:00+07:00","source":"administrator"},
            {"event_id":"02","event_type":"realized_pnl","amount":"110","currency":"IDR","effective_at":"2026-01-02T10:00:00+07:00","source":"ledger"},
            {"event_id":"03","event_type":"redemption","amount":"110","currency":"IDR","effective_at":"2026-01-03T10:00:00+07:00","source":"administrator"},
        ]
        result = calculate_unitized_nav("1000", "100", events)
        self.assertEqual(result["closing_nav"], "1100")
        self.assertEqual(result["closing_units"], "100")
        self.assertEqual(result["closing_nav_per_unit"], "11")
        self.assertEqual(result["unit_price_return_pct"], "10")
        self.assertEqual(result["reconciliation_status"], "calculated_unverified")

    def test_unitized_nav_supports_loss_events_and_rejects_over_redemption(self):
        loss = calculate_unitized_nav("1000", "100", [
            {"event_id":"loss","event_type":"realized_loss","amount":"100","currency":"USD","effective_at":"2026-01-01T00:00:00Z","source":"ledger"}
        ])
        self.assertEqual(loss["closing_nav"], "900")
        with self.assertRaises(AnalyticsError):
            calculate_unitized_nav("1000", "100", [
                {"event_id":"redeem","event_type":"redemption","amount":"1100","currency":"USD","effective_at":"2026-01-01T00:00:00Z","source":"admin"}
            ])

    def test_unitized_nav_rejects_duplicate_ids_and_mixed_currency(self):
        event = {"event_id":"x","event_type":"income","amount":"1","currency":"USD","effective_at":"2026-01-01T00:00:00Z","source":"ledger"}
        with self.assertRaises(AnalyticsError):
            calculate_unitized_nav(100, 10, [event, event])
        other = {**event, "event_id":"y", "currency":"IDR"}
        with self.assertRaises(AnalyticsError):
            calculate_unitized_nav(100, 10, [event, other])


if __name__ == "__main__":
    unittest.main()
