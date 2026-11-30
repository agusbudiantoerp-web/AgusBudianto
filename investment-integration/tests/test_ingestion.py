import json
import unittest

from core.ingestion import ImportError, import_source_file


class SourceImportTests(unittest.TestCase):
    def csv_bytes(self, rows=None):
        rows = rows or [
            "instrument_id,ticker,exchange,asset_class,currency",
            "IDX:BBCA,BBCA,IDX,equity,IDR",
        ]
        return ("\n".join(rows) + "\n").encode("utf-8")

    def test_csv_import_creates_canonical_records_with_explicit_provenance(self):
        result = import_source_file(
            "instruments.csv", self.csv_bytes(), "idx_terminal", "instruments",
            "2026-11-30T09:00:00Z", "historical",
        )
        self.assertEqual(result["record_count"], 1)
        self.assertEqual(result["records"][0]["source"], "idx_terminal")
        self.assertEqual(result["import_mode"], "csv_with_operator_provenance")

    def test_json_envelope_import(self):
        payload = {
            "schema_version": "1.0",
            "data": [{"instrument_id": "IDX:BBCA", "ticker": "BBCA", "exchange": "IDX",
                      "asset_class": "equity", "currency": "IDR"}],
            "meta": {"source": "ai_equity_research", "as_of": "2026-11-30T09:00:00Z",
                     "data_status": "historical"},
        }
        result = import_source_file("export.json", json.dumps(payload).encode(),
                                    "ai_equity_research", "instruments")
        self.assertEqual(result["record_count"], 1)
        self.assertEqual(result["import_mode"], "json_envelope")

    def test_csv_requires_provenance_and_rejects_duplicate_keys(self):
        with self.assertRaises(ImportError):
            import_source_file("instruments.csv", self.csv_bytes(), "idx_terminal", "instruments")
        duplicate = self.csv_bytes([
            "instrument_id,ticker,exchange,asset_class,currency",
            "IDX:BBCA,BBCA,IDX,equity,IDR",
            "IDX:BBCA,BBCA,IDX,equity,IDR",
        ])
        with self.assertRaises(ImportError):
            import_source_file("instruments.csv", duplicate, "idx_terminal", "instruments",
                               "2026-11-30T09:00:00Z", "historical")

    def test_rejects_malformed_json_envelope_metadata_and_scalar_data(self):
        malformed = [
            {"schema_version": "1.0", "data": [], "meta": None},
            {"schema_version": "1.0", "data": "scalar",
             "meta": {"source": "idx_terminal", "as_of": "2026-11-30T09:00:00Z", "data_status": "historical"}},
        ]
        for payload in malformed:
            with self.subTest(payload=payload), self.assertRaises(ImportError):
                import_source_file("bad.json", json.dumps(payload).encode(),
                                   "idx_terminal", "instruments")

    def test_rejects_unknown_source_oversized_and_unsupported_file(self):
        with self.assertRaises(ImportError):
            import_source_file("x.csv", self.csv_bytes(), "unknown", "instruments",
                               "2026-11-30T09:00:00Z", "historical")
        with self.assertRaises(ImportError):
            import_source_file("x.csv", b"x" * (5 * 1024 * 1024 + 1), "idx_terminal",
                               "instruments", "2026-11-30T09:00:00Z", "historical")
        with self.assertRaises(ImportError):
            import_source_file("x.xlsx", b"content", "idx_terminal", "instruments")


if __name__ == "__main__":
    unittest.main()
