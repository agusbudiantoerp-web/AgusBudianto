from __future__ import annotations

from collections import Counter
from typing import Any


MAX_DEPTH = 5
MAX_FIELDS = 250
MAX_ARRAY_SAMPLE = 20


def _kind(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    return type(value).__name__


def inspect_payload_shape(payload: Any) -> dict[str, Any]:
    """Describe observed JSON structure only; never infer financial meaning or canonical mappings."""
    fields: dict[str, Counter] = {}
    array_paths: dict[str, dict[str, Any]] = {}
    visited = 0

    def walk(value: Any, path: str, depth: int) -> None:
        nonlocal visited
        if depth > MAX_DEPTH or visited >= MAX_FIELDS:
            return
        if isinstance(value, dict):
            for key, child in value.items():
                if visited >= MAX_FIELDS:
                    break
                child_path = f"{path}.{key}" if path else str(key)
                fields.setdefault(child_path, Counter())[_kind(child)] += 1
                visited += 1
                if isinstance(child, list):
                    objects = [item for item in child[:MAX_ARRAY_SAMPLE] if isinstance(item, dict)]
                    array_paths[child_path] = {
                        "array_length": len(child),
                        "object_sample_count": len(objects),
                        "sample_object_fields": sorted({str(k) for item in objects for k in item.keys()}),
                    }
                    for index, item in enumerate(objects[:3]):
                        walk(item, f"{child_path}[]", depth + 1)
                elif isinstance(child, dict):
                    walk(child, child_path, depth + 1)
        elif isinstance(value, list):
            for item in value[:3]:
                if isinstance(item, dict):
                    walk(item, f"{path}[]", depth + 1)

    walk(payload, "", 0)
    return {
        "root_type": _kind(payload),
        "field_count": len(fields),
        "truncated": visited >= MAX_FIELDS,
        "fields": [
            {"path": path, "observed_types": dict(sorted(counts.items()))}
            for path, counts in sorted(fields.items())
        ],
        "arrays": [
            {"path": path, **details}
            for path, details in sorted(array_paths.items())
        ],
        "mapping_status": "unmapped",
        "canonicalization_performed": False,
        "notice": (
            "Observed JSON keys and types only. This report does not validate financial semantics, "
            "timestamps, currencies, identifiers, completeness, provenance, or source accuracy."
        ),
    }
