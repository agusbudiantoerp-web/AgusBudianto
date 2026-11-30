import unittest

from core.normalization import NormalizationError, normalize_source_payload


class SourceNormalizationTests(unittest.TestCase):
    def envelope(self, source="ai_equity_research", data=None, status="historical"):
        return {
            "schema_version": "1.0",
            "data": data if data is not None else [{
                "instrument_id": "IDX:BBCA",
                "ticker": "BBCA",
                "exchange": "IDX",
                "asset_class": "equity",
                "currency": "IDR",
            }],
            "meta": {
                "source": source,
                "as_of": "2026-11-30T09:00:00Z",
                "data_status": status,
            },
        }

    def test_normalizes_instrument_and_binds_source_provenance(self):
        result = normalize_source_payload("ai_equity_research", "instruments", self.envelope())
        self.assertEqual(result["normalization_status"], "validated")
        self.assertEqual(result["record_count"], 1)
        self.assertEqual(result["records"][0]["ticker"], "BBCA")
        self.assertEqual(result["records"][0]["currency"], "IDR")

    def test_normalizes_market_bar_with_envelope_status(self):
        bar = {
            "instrument_id": "IDX:BBCA",
            "timestamp": "2026-11-30T09:00:00Z",
            "open": 9000,
            "high": 9200,
            "low": 8900,
            "close": 9100,
            "volume": 100000,
            "currency": "IDR",
            "is_adjusted": True,
        }
        result = normalize_source_payload(
            "idx_terminal", "market-bars", self.envelope("idx_terminal", [bar], "delayed")
        )
        self.assertEqual(result["records"][0]["source"], "idx_terminal")
        self.assertEqual(result["records"][0]["data_status"], "delayed")

    def test_rejects_source_spoofing_and_status_conflict(self):
        row = self.envelope()["data"][0]
        row["source"] = "quant_terminal"
        with self.assertRaises(NormalizationError):
            normalize_source_payload("ai_equity_research", "instruments", self.envelope(data=[row]))
        bar = {
            "instrument_id": "IDX:BBCA", "timestamp": "2026-11-30T09:00:00Z",
            "open": 9000, "high": 9200, "low": 8900, "close": 9100,
            "volume": 1, "currency": "IDR", "is_adjusted": True, "data_status": "live",
        }
        with self.assertRaises(NormalizationError):
            normalize_source_payload("idx_terminal", "market-bars", self.envelope("idx_terminal", [bar], "historical"))

    def test_rejects_invalid_canonical_fields_and_unsupported_resource(self):
        with self.assertRaises(NormalizationError):
            normalize_source_payload("ai_equity_research", "instruments", self.envelope(data=[{"ticker": "BBCA"}]))
        with self.assertRaises(NormalizationError):
            normalize_source_payload("ai_equity_research", "quant/strategies", self.envelope())

    def test_rejects_empty_and_non_object_records(self):
        for data in ([], ["not-an-object"]):
            with self.subTest(data=data), self.assertRaises(NormalizationError):
                normalize_source_payload("ai_equity_research", "instruments", self.envelope(data=data))


    def test_revalidates_envelope_schema_status_and_as_of(self):
        invalid_envelopes = []
        payload = self.envelope()
        payload["schema_version"] = "2.0"
        invalid_envelopes.append(payload)
        payload = self.envelope()
        payload["meta"]["data_status"] = "liv"
        invalid_envelopes.append(payload)
        payload = self.envelope()
        payload["meta"]["as_of"] = "2026-11-30T09:00:00"
        invalid_envelopes.append(payload)
        for payload in invalid_envelopes:
            with self.subTest(payload=payload), self.assertRaises(NormalizationError):
                normalize_source_payload("ai_equity_research", "instruments", payload)


if __name__ == "__main__":
    unittest.main()
