import json
import os
import unittest
from unittest.mock import patch

from core.adapters import check_source_health


class FakeResponse:
    status = 200

    def __init__(self, payload=b'{"status":"ok"}', content_type="application/json"):
        self.payload = payload
        self.headers = {"Content-Type": content_type}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self.payload[:size]


class FakeOpener:
    def __init__(self, response=None, error=None):
        self.response = response or FakeResponse()
        self.error = error
        self.request = None
        self.timeout = None

    def open(self, request, timeout):
        self.request = request
        self.timeout = timeout
        if self.error:
            raise self.error
        return self.response


class AdapterHealthTests(unittest.TestCase):
    def test_health_check_uses_optional_bearer_token(self):
        opener = FakeOpener()
        with patch.dict(os.environ, {
            "IIP_AI_EQUITY_API_URL": "https://api.example.test",
            "IIP_AI_EQUITY_API_TOKEN": "test-token",
        }, clear=False), patch("core.adapters.urllib.request.build_opener", return_value=opener):
            result = check_source_health("ai_equity_research")
        self.assertEqual(result.status, "healthy")
        self.assertEqual(opener.request.get_header("Authorization"), "Bearer test-token")
        self.assertEqual(opener.request.get_method(), "GET")
        self.assertTrue(opener.request.full_url.endswith("/health"))

    def test_health_check_does_not_require_token_for_public_health_route(self):
        opener = FakeOpener()
        with patch.dict(os.environ, {
            "IIP_TSFA_API_URL": "https://tsfa.example.test",
        }, clear=False):
            os.environ.pop("IIP_TSFA_API_TOKEN", None)
            with patch("core.adapters.urllib.request.build_opener", return_value=opener):
                result = check_source_health("tsfa_master_v15")
        self.assertEqual(result.status, "healthy")
        self.assertIsNone(opener.request.get_header("Authorization"))

    def test_non_json_health_response_is_rejected(self):
        opener = FakeOpener(FakeResponse(b"ok", "text/plain"))
        with patch.dict(os.environ, {"IIP_QUANT_API_URL": "https://quant.example.test"}):
            with patch("core.adapters.urllib.request.build_opener", return_value=opener):
                result = check_source_health("quant_terminal")
        self.assertEqual(result.status, "invalid_response")

    def test_oversized_health_response_is_rejected(self):
        opener = FakeOpener(FakeResponse(b"x" * 16_385))
        with patch.dict(os.environ, {"IIP_IDX_API_URL": "https://idx.example.test"}):
            with patch("core.adapters.urllib.request.build_opener", return_value=opener):
                result = check_source_health("idx_terminal")
        self.assertEqual(result.status, "invalid_response")

    def test_endpoint_query_and_fragment_are_rejected(self):
        with patch.dict(os.environ, {"IIP_PEVC_API_URL": "https://pevc.example.test?token=x"}):
            result = check_source_health("pevc_engine")
        self.assertEqual(result.status, "invalid_config")
        self.assertNotIn("token=x", result.detail)

    def test_unconfigured_source_is_reported_without_network(self):
        with patch.dict(os.environ, {}, clear=True):
            result = check_source_health("ai_equity_research")
        self.assertEqual(result.status, "not_configured")
        self.assertFalse(result.configured)


if __name__ == "__main__":
    unittest.main()
