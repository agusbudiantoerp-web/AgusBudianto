import unittest

from core.mapping_workbench import MappingProposalError, build_mapping_proposal


class MappingProposalTests(unittest.TestCase):
    def setUp(self):
        self.profile = {"fields": [
            {"path": "data[].ticker", "observed_types": {"string": 2}},
            {"path": "data[].price", "observed_types": {"number": 2}},
            {"path": "meta.updated", "observed_types": {"string": 1}},
        ]}

    def test_creates_pending_proposal_without_transforming(self):
        result = build_mapping_proposal(
            source_id="idx_terminal", route="/api/snapshot", resource="instruments",
            observed_profile=self.profile, mappings={"ticker": "data[].ticker"},
        )
        self.assertEqual(result["review"]["status"], "pending_operator_review")
        self.assertFalse(result["canonicalization_performed"])
        self.assertFalse(result["source_modified"])

    def test_rejects_unobserved_source_path(self):
        with self.assertRaises(MappingProposalError):
            build_mapping_proposal(
                source_id="idx_terminal", route="/api/snapshot", resource="instruments",
                observed_profile=self.profile, mappings={"ticker": "data[].symbol"},
            )

    def test_rejects_unknown_target_and_duplicate_source_paths(self):
        common = dict(source_id="idx_terminal", route="/api/snapshot",
                      observed_profile=self.profile)
        with self.assertRaises(MappingProposalError):
            build_mapping_proposal(resource="instruments", mappings={"price": "data[].price"}, **common)
        with self.assertRaises(MappingProposalError):
            build_mapping_proposal(resource="instruments",
                mappings={"ticker": "data[].ticker", "exchange": "data[].ticker"}, **common)

    def test_approval_requires_reviewer(self):
        with self.assertRaises(MappingProposalError):
            build_mapping_proposal(
                source_id="idx_terminal", route="/api/snapshot", resource="instruments",
                observed_profile=self.profile, mappings={"ticker": "data[].ticker"},
                operator_approved=True,
            )
        approved = build_mapping_proposal(
            source_id="idx_terminal", route="/api/snapshot", resource="instruments",
            observed_profile=self.profile, mappings={"ticker": "data[].ticker"},
            operator_approved=True, reviewer="operator@example.test",
        )
        self.assertEqual(approved["review"]["status"], "approved_for_separate_implementation_review")


if __name__ == "__main__":
    unittest.main()
