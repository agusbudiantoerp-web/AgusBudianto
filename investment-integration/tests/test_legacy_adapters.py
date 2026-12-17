import json
import os
import unittest
from unittest.mock import patch

from core.api_client import ReadOnlyAPIError
from core.legacy_adapters import read_legacy_get


class FakeResponse:
    status = 200
    headers = {"Content-Type": "application/json"}

    def __init__(self, payload=b'{"rows":[]}'):
        self.payload = payload

    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, size=-1): return self.payload[:size]


class FakeOpener:
    def __init__(self, response=None):
        self.response = response or FakeResponse()
        self.request = None
        self.timeout = None
    def open(self, request, timeout):
        self.request, self.timeout = request, timeout
        return self.response


class LegacyAdapterTests(unittest.TestCase):
    def test_quant_route_is_read_only_and_never_claims_provenance(self):
        opener = FakeOpener()
        with patch.dict(os.environ, {"IIP_QUANT_API_URL": "http://127.0.0.1:8000"}):
            with patch("core.legacy_adapters.urllib.request.build_opener", return_value=opener):
                result = read_legacy_get("quant_terminal", "/api/data")
        self.assertEqual(opener.request.get_method(), "GET")
        self.assertEqual(result["integration_mode"], "legacy_raw_diagnostic")
        self.assertFalse(result["canonicalized"])
        self.assertFalse(result["provenance_verified"])

    def test_unknown_route_is_rejected_before_network(self):
        with self.assertRaises(ReadOnlyAPIError):
            read_legacy_get("idx_terminal", "/api/upload")

    def test_tsfa_and_pevc_without_verified_routes_are_rejected(self):
        with self.assertRaises(ReadOnlyAPIError):
            read_legacy_get("tsfa_master_v15", "/api/data")
        with self.assertRaises(ReadOnlyAPIError):
            read_legacy_get("pevc_engine", "/api/deals")

    def test_non_json_response_is_rejected(self):
        response = FakeResponse(b"<html></html>")
        response.headers = {"Content-Type": "text/html"}
        opener = FakeOpener(response)
        with patch.dict(os.environ, {"IIP_IDX_API_URL": "http://localhost:8100"}):
            with patch("core.legacy_adapters.urllib.request.build_opener", return_value=opener):
                with self.assertRaises(ReadOnlyAPIError):
                    read_legacy_get("idx_terminal", "/api/snapshot")


if __name__ == "__main__":
    unittest.main()
