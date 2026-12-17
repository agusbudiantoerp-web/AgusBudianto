import unittest

from core.mapping_execution import MappingExecutionError, execute_approved_mapping


class MappingExecutionTests(unittest.TestCase):
    def setUp(self):
        self.payload = {"data": [
            {"id": "IDX:BBCA", "symbol": "BBCA", "market": "IDX", "type": "equity", "ccy": "IDR"},
            {"id": "IDX:BBRI", "symbol": "BBRI", "market": "IDX", "type": "equity", "ccy": "IDR"},
        ]}
        fields = ["instrument_id", "ticker", "exchange", "asset_class", "currency"]
        paths = ["data[].id", "data[].symbol", "data[].market", "data[].type", "data[].ccy"]
        self.proposal = {
            "proposal_version": "1.0",
            "source": {"source_id": "idx_terminal", "route": "/api/snapshot"},
            "target": {"resource": "instruments"},
            "observed_source_paths": paths,
            "mappings": [{"canonical_field": f, "observed_source_path": p} for f, p in zip(fields, paths)],
            "review": {"status": "approved_for_separate_implementation_review", "reviewer": "reviewer@example.test"},
        }
        self.attestations = {field: "Reviewed meaning and source units" for field in fields}
        self.kwargs = dict(
            payload=self.payload, proposal=self.proposal, as_of="2026-12-01T06:00:00+08:00",
            data_status="historical", metadata_attested=True, semantic_attestations=self.attestations,
        )

    def test_executes_reviewed_mapping_and_marks_provenance_unverified(self):
        result = execute_approved_mapping(**self.kwargs)
        self.assertEqual(result["record_count"], 2)
        self.assertEqual(result["records"][0]["ticker"], "BBCA")
        self.assertEqual(result["normalization_status"], "validated_operator_mapped_unverified_provenance")
        self.assertFalse(result["mapping_execution"]["provenance_verified"])
        self.assertFalse(result["mapping_execution"]["source_modified"])

    def test_rejects_unapproved_proposal_and_missing_metadata_attestation(self):
        self.proposal["review"]["status"] = "pending_operator_review"
        with self.assertRaises(MappingExecutionError):
            execute_approved_mapping(**self.kwargs)
        self.proposal["review"]["status"] = "approved_for_separate_implementation_review"
        self.kwargs["metadata_attested"] = False
        with self.assertRaises(MappingExecutionError):
            execute_approved_mapping(**self.kwargs)

    def test_requires_all_canonical_fields_and_semantic_notes(self):
        self.proposal["mappings"].pop()
        with self.assertRaises(MappingExecutionError):
            execute_approved_mapping(**self.kwargs)
        self.proposal["mappings"].append({"canonical_field": "currency", "observed_source_path": "data[].ccy"})
        self.attestations["currency"] = "short"
        with self.assertRaises(MappingExecutionError):
            execute_approved_mapping(**self.kwargs)

    def test_rejects_naive_timestamp_and_invalid_contract_values(self):
        self.kwargs["as_of"] = "2026-12-01T06:00:00"
        with self.assertRaises(MappingExecutionError):
            execute_approved_mapping(**self.kwargs)
        self.kwargs["as_of"] = "2026-12-01T06:00:00Z"
        self.payload["data"][0]["ccy"] = ""
        with self.assertRaises(MappingExecutionError):
            execute_approved_mapping(**self.kwargs)


if __name__ == "__main__":
    unittest.main()
