from __future__ import annotations

from datetime import datetime
from typing import Any

from core.normalization import NormalizationError, normalize_source_payload
from core.mapping_workbench import RESOURCE_FIELDS


REQUIRED_FIELDS = {
    "instruments": {"instrument_id", "ticker", "exchange", "asset_class", "currency"},
    "market-bars": {"instrument_id", "timestamp", "open", "high", "low", "close", "volume", "currency", "is_adjusted"},
    "portfolios/positions": {"portfolio_id", "instrument_id", "quantity", "cost_basis", "currency", "valuation_time"},
    "portfolios/valuations": {"portfolio_id", "valuation_time", "nav", "cash", "currency"},
    "research/signals": {"signal_id", "instrument_id", "strategy_id", "as_of", "direction", "score", "model_version", "evidence"},
}


class MappingExecutionError(ValueError):
    """Raised when a reviewed mapping cannot safely produce canonical records."""


def _path_parts(path: str) -> list[str]:
    return [part for part in path.replace("[]", ".[]").split(".") if part]


def _resolve(record: Any, parts: list[str]) -> Any:
    value = record
    for part in parts:
        if part == "[]":
            raise MappingExecutionError("Array marker is not valid inside a record-relative field path.")
        if not isinstance(value, dict) or part not in value:
            raise MappingExecutionError(f"Observed source path could not be resolved: {'.'.join(parts)}")
        value = value[part]
    if isinstance(value, (dict, list)) or value is None:
        raise MappingExecutionError("Mapped fields must resolve to non-null scalar values.")
    return value


def _records_at_path(payload: Any, array_path: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    value = payload
    prefix: list[str] = []
    for part in array_path:
        if not isinstance(value, dict) or part not in value:
            raise MappingExecutionError("Mapped array path no longer exists in the source payload.")
        value = value[part]
        prefix.append(part)
    if not isinstance(value, list) or not value or any(not isinstance(row, dict) for row in value):
        raise MappingExecutionError("Mapped array must contain one or more object records.")
    return value, prefix


def execute_approved_mapping(
    *,
    payload: Any,
    proposal: dict[str, Any],
    as_of: str,
    data_status: str,
    metadata_attested: bool,
    semantic_attestations: dict[str, str],
) -> dict[str, Any]:
    """Transform raw payload with a reviewed proposal and validate canonical contracts.

    The output is explicitly operator-attested, not independently provenance-verified.
    """
    if not isinstance(proposal, dict) or proposal.get("proposal_version") != "1.0":
        raise MappingExecutionError("A version 1.0 mapping proposal is required.")
    if proposal.get("review", {}).get("status") != "approved_for_separate_implementation_review":
        raise MappingExecutionError("Mapping proposal must be approved and include reviewer identity.")
    if not proposal.get("review", {}).get("reviewer", "").strip():
        raise MappingExecutionError("Approved mapping reviewer identity is missing.")
    source_id = proposal.get("source", {}).get("source_id")
    route = proposal.get("source", {}).get("route")
    resource = proposal.get("target", {}).get("resource")
    if not isinstance(payload, (dict, list)):
        raise MappingExecutionError("Raw source payload must be a JSON object or array.")
    if not isinstance(route, str) or not route.startswith("/"):
        raise MappingExecutionError("Proposal source route is invalid.")
    if not metadata_attested:
        raise MappingExecutionError("Operator must attest the supplied as-of timestamp and data status.")
    try:
        parsed = datetime.fromisoformat(str(as_of).replace("Z", "+00:00"))
    except ValueError as exc:
        raise MappingExecutionError("as_of must be a valid timezone-aware ISO-8601 datetime.") from exc
    if parsed.tzinfo is None:
        raise MappingExecutionError("as_of must include a timezone.")
    if data_status not in {"live", "delayed", "historical", "snapshot", "simulated"}:
        raise MappingExecutionError("Unsupported data status.")
    mappings = proposal.get("mappings")
    if not isinstance(mappings, list) or not mappings:
        raise MappingExecutionError("Proposal has no field mappings.")
    targets = {item.get("canonical_field") for item in mappings if isinstance(item, dict)}
    if targets != {item.get("canonical_field") for item in mappings}:
        raise MappingExecutionError("Malformed mapping entries.")
    if not REQUIRED_FIELDS.get(resource):
        raise MappingExecutionError("Canonical target resource is not supported.")
    missing = REQUIRED_FIELDS[resource] - targets
    if missing:
        raise MappingExecutionError("Required canonical fields are unmapped: " + ", ".join(sorted(missing)))
    if not isinstance(semantic_attestations, dict):
        raise MappingExecutionError("Semantic attestations are required for mapped fields.")
    for target in targets:
        note = semantic_attestations.get(target)
        if not isinstance(note, str) or len(note.strip()) < 8:
            raise MappingExecutionError(f"Add a meaningful semantic/unit interpretation for {target}.")
    observed = set(proposal.get("observed_source_paths", []))
    if any(item.get("observed_source_path") not in observed for item in mappings):
        raise MappingExecutionError("Proposal contains a source path that was not observed.")
    paths = {item["canonical_field"]: _path_parts(item["observed_source_path"]) for item in mappings}
    array_positions = [i for i, parts in enumerate(paths.values()) if "[]" in parts]
    if array_positions:
        prefixes = {tuple(parts[:parts.index("[]")]) for parts in paths.values() if "[]" in parts}
        if len(prefixes) != 1:
            raise MappingExecutionError("All array-based mappings must refer to the same source record array.")
        prefix = list(next(iter(prefixes)))
        records, _ = _records_at_path(payload, prefix)
        canonical_rows = []
        for record in records:
            row = {}
            for target, parts in paths.items():
                if "[]" in parts:
                    marker = parts.index("[]")
                    if parts[:marker] != prefix:
                        raise MappingExecutionError("Array path prefix mismatch.")
                    row[target] = _resolve(record, parts[marker + 1:])
                else:
                    row[target] = _resolve(payload, parts)
            canonical_rows.append(row)
    else:
        canonical_rows = [{target: _resolve(payload, parts) for target, parts in paths.items()}]
    envelope = {
        "schema_version": "1.0",
        "data": canonical_rows,
        "meta": {"source": source_id, "as_of": as_of, "data_status": data_status},
    }
    try:
        result = normalize_source_payload(source_id, resource, envelope)
    except (NormalizationError, TypeError, ValueError, KeyError) as exc:
        raise MappingExecutionError(f"Canonical contract validation failed: {exc}") from exc
    result["normalization_status"] = "validated_operator_mapped_unverified_provenance"
    result["mapping_execution"] = {
        "proposal_version": "1.0",
        "reviewer": proposal["review"]["reviewer"],
        "source_route": route,
        "semantic_attestations": {key: semantic_attestations[key].strip() for key in sorted(targets)},
        "metadata_attested_by_operator": True,
        "provenance_verified": False,
        "canonicalization_performed": True,
        "source_modified": False,
        "notice": "Canonical contract checks passed, but source semantics and provenance are operator-attested and not independently verified.",
    }
    result["limitations"] += " Legacy mapping semantics and metadata were operator-attested; provenance is not independently verified. No source write or persistent database write occurred."
    return result
