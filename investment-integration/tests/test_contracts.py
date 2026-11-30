import unittest

from core.contracts import ContractError, Instrument, MarketBar, PortfolioValuation, ResearchSignal, to_payload


class ContractTests(unittest.TestCase):
    def test_instrument_normalizes_identifiers(self):
        record = Instrument.from_dict({
            "instrument_id": "IDX:BBCA", "ticker": "bbca", "exchange": "idx",
            "asset_class": "EQUITY", "currency": "idr"
        })
        self.assertEqual(record.ticker, "BBCA")
        self.assertEqual(record.currency, "IDR")

    def test_market_bar_requires_timezone_and_provenance(self):
        payload = {
            "instrument_id": "IDX:BBCA", "timestamp": "2026-11-30T09:00:00+07:00",
            "open": 9000, "high": 9100, "low": 8950, "close": 9050,
            "volume": 1000, "currency": "idr", "source": "vendor-a",
            "is_adjusted": True, "data_status": "delayed"
        }
        record = MarketBar.from_dict(payload)
        self.assertEqual(record.data_status, "delayed")
        self.assertTrue(record.timestamp.endswith("+00:00"))
        payload["timestamp"] = "2026-11-30T09:00:00"
        with self.assertRaises(ContractError):
            MarketBar.from_dict(payload)

    def test_portfolio_valuation_keeps_reconciliation_state(self):
        record = PortfolioValuation.from_dict({
            "portfolio_id": "FUND-A", "valuation_time": "2026-11-30T09:00:00Z",
            "nav": "1000000", "cash": "250000", "currency": "USD",
            "source": "administrator-export", "reconciliation_status": "unverified"
        })
        self.assertEqual(record.reconciliation_status, "unverified")
        self.assertEqual(to_payload(record)["nav"], "1000000")

    def test_signal_score_bounds(self):
        payload = {
            "signal_id": "sig-1", "instrument_id": "IDX:BBCA", "strategy_id": "value",
            "as_of": "2026-11-30T09:00:00Z", "direction": "buy", "score": 82,
            "model_version": "1.0.0", "evidence": "validated snapshot", "source": "research"
        }
        self.assertEqual(ResearchSignal.from_dict(payload).score, "82")
        payload["score"] = 101
        with self.assertRaises(ContractError):
            ResearchSignal.from_dict(payload)


if __name__ == "__main__":
    unittest.main()
