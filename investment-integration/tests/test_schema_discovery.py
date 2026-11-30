import unittest

from core.schema_discovery import inspect_payload_shape


class SchemaDiscoveryTests(unittest.TestCase):
    def test_profiles_nested_objects_and_arrays_without_mapping(self):
        payload = {
            "data": [
                {"symbol": "BBCA", "price": 9000, "holders": [{"name": "A", "pct": 2.5}]},
                {"symbol": "BBRI", "price": 4000, "holders": []},
            ],
            "meta": {"updated": "2026-11-30T09:00:00Z"},
        }
        result = inspect_payload_shape(payload)
        paths = {field["path"] for field in result["fields"]}
        self.assertIn("data[].symbol", paths)
        self.assertIn("data[].price", paths)
        self.assertIn("meta.updated", paths)
        self.assertEqual(result["mapping_status"], "unmapped")
        self.assertFalse(result["canonicalization_performed"])
        self.assertEqual(result["arrays"][0]["array_length"], 2)

    def test_handles_scalar_and_empty_payloads(self):
        self.assertEqual(inspect_payload_shape(None)["root_type"], "null")
        self.assertEqual(inspect_payload_shape([])["root_type"], "array")
        self.assertEqual(inspect_payload_shape({"data": []})["arrays"][0]["array_length"], 0)

    def test_field_walk_is_bounded(self):
        payload = {f"field_{i}": i for i in range(400)}
        result = inspect_payload_shape(payload)
        self.assertLessEqual(result["field_count"], 250)
        self.assertTrue(result["truncated"])


if __name__ == "__main__":
    unittest.main()
