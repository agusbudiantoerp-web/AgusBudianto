import json
import os
import unittest
from unittest.mock import patch

from core.api_client import ReadOnlyAPIError, _resource_path, _base_url, read_only_get, validate_response_envelope


class APIClientTests(unittest.TestCase):
    def test_allowlisted_resource_and_encoded_portfolio_id(self):
        self.assertEqual(_resource_path("market-bars"), "market-bars")
        self.assertEqual(
            _resource_path("portfolios/positions", {"portfolio_id": "FUND A/1"}),
            "portfolios/FUND%20A%2F1/positions",
        )

    def test_rejects_write_or_unknown_resource(self):
        with self.assertRaises(ReadOnlyAPIError):
            _resource_path("orders")
        with self.assertRaises(ReadOnlyAPIError):
            _resource_path("../../secrets")

    def test_read_only_get_rejects_unbounded_timeout_before_network(self):
        for timeout in (0, -1, 61, float("inf")):
            with self.subTest(timeout=timeout), self.assertRaises(ReadOnlyAPIError):
                read_only_get("ai_equity_research", "instruments", timeout_seconds=timeout)

    def test_requires_https_for_remote_endpoint(self):
        with patch.dict(os.environ, {"IIP_AI_EQUITY_API_URL": "http://example.com"}):
            with self.assertRaises(ReadOnlyAPIError):
                _base_url("ai_equity_research")

    def test_rejects_embedded_credentials(self):
        with patch.dict(os.environ, {"IIP_AI_EQUITY_API_URL": "https://user:pass@example.com"}):
            with self.assertRaises(ReadOnlyAPIError):
                _base_url("ai_equity_research")


    def test_validates_source_identity_and_canonical_envelope(self):
        payload = {
            "schema_version": "1.0",
            "data": [{"instrument_id": "IDX:BBCA"}],
            "meta": {
                "source": "ai_equity_research",
                "as_of": "2026-11-30T09:00:00Z",
                "data_status": "historical",
            },
        }
        self.assertEqual(
            validate_response_envelope(payload, "ai_equity_research")["meta"]["source"],
            "ai_equity_research",
        )
        payload["meta"]["source"] = "quant_terminal"
        with self.assertRaisesRegex(ReadOnlyAPIError, "does not match"):
            validate_response_envelope(payload, "ai_equity_research")

    def test_rejects_non_object_records_and_invalid_provenance(self):
        base = {
            "schema_version": "1.0",
            "data": [{"id": "1"}],
            "meta": {
                "source": "idx_terminal",
                "as_of": "2026-11-30T09:00:00Z",
                "data_status": "live",
            },
        }
        invalid = []
        record = json.loads(json.dumps(base))
        record["data"] = [{"id": "1"}, "unexpected"]
        invalid.append(record)
        record = json.loads(json.dumps(base))
        record["meta"]["data_status"] = "liv"
        invalid.append(record)
        record = json.loads(json.dumps(base))
        record["meta"]["as_of"] = "2026-11-30T09:00:00"
        invalid.append(record)
        for payload in invalid:
            with self.subTest(payload=payload), self.assertRaises(ReadOnlyAPIError):
                validate_response_envelope(payload, "idx_terminal")

    def test_rejects_unknown_expected_source(self):
        payload = {
            "schema_version": "1.0",
            "data": [],
            "meta": {
                "source": "unknown",
                "as_of": "2026-11-30T09:00:00Z",
                "data_status": "historical",
            },
        }
        with self.assertRaises(ReadOnlyAPIError):
            validate_response_envelope(payload, "unknown")


if __name__ == "__main__":
    unittest.main()
