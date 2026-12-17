import unittest

from core.contracts import (
    ContractError, FundLedgerEvent, Instrument, MarketBar,
    PortfolioPosition, PortfolioValuation, ResearchSignal, to_payload,
)


class ContractTests(unittest.TestCase):
    def test_instrument_normalizes_identifiers(self):
        record = Instrument.from_dict({
            "instrument_id": "IDX:BBCA", "ticker": "bbca", "exchange": "idx",
            "asset_class": "EQUITY", "currency": "idr"
        })
        self.assertEqual(record.ticker, "BBCA")
        self.assertEqual(record.currency, "IDR")

    def test_market_bar_requires_timezone_provenance_and_valid_ohlc(self):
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
        payload["timestamp"] = "2026-11-30T09:00:00Z"
        payload["high"] = 8990
        with self.assertRaises(ContractError):
            MarketBar.from_dict(payload)

    def test_portfolio_position_requires_timezone_and_positive_quantity(self):
        payload = {
            "portfolio_id": "FUND-A", "instrument_id": "IDX:BBCA",
            "quantity": 100, "cost_basis": 8000, "currency": "IDR",
            "valuation_time": "2026-11-30T09:00:00Z", "source": "custodian"
        }
        record = PortfolioPosition.from_dict(payload)
        self.assertEqual(record.quantity, "100")
        payload["quantity"] = 0
        with self.assertRaises(ContractError):
            PortfolioPosition.from_dict(payload)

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

    def test_fund_ledger_event_is_versioned_and_auditable(self):
        record = FundLedgerEvent.from_dict({
            "event_id": "evt-1", "fund_id": "FUND-A", "event_type": "subscription",
            "amount": "100000", "currency": "IDR",
            "effective_at": "2026-11-30T09:00:00+07:00", "source": "administrator",
            "approval_id": "approval-1"
        })
        self.assertEqual(record.currency, "IDR")
        self.assertEqual(record.event_type, "subscription")
        self.assertIsNotNone(record.approval_id)


if __name__ == "__main__":
    unittest.main()
