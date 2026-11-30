import json
import os
import unittest
from unittest.mock import patch

from core.api_client import ReadOnlyAPIError, _resource_path, _base_url, read_only_get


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


if __name__ == "__main__":
    unittest.main()
