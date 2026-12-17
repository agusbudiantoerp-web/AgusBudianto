from __future__ import annotations

from dataclasses import fields
from typing import Any

from core.contracts import Instrument, MarketBar, PortfolioPosition, PortfolioValuation, ResearchSignal

RESOURCE_FIELDS = {
    "instruments": {item.name for item in fields(Instrument)},
    "market-bars": {item.name for item in fields(MarketBar)},
    "portfolios/positions": {item.name for item in fields(PortfolioPosition)},
    "portfolios/valuations": {item.name for item in fields(PortfolioValuation)},
    "research/signals": {item.name for item in fields(ResearchSignal)},
}


class MappingProposalError(ValueError):
    """Raised when an operator mapping proposal is malformed or unsafe."""


def build_mapping_proposal(
    *,
    source_id: str,
    route: str,
    resource: str,
    observed_profile: dict[str, Any],
    mappings: dict[str, str],
    operator_approved: bool = False,
    reviewer: str = "",
    review_note: str = "",
) -> dict[str, Any]:
    """Validate and describe a human-reviewed mapping proposal; never transform records."""
    if not isinstance(source_id, str) or not source_id.strip():
        raise MappingProposalError("source_id is required.")
    if not isinstance(route, str) or not route.startswith("/") or ".." in route.split("/"):
        raise MappingProposalError("A source route beginning with '/' is required.")
    if resource not in RESOURCE_FIELDS:
        raise MappingProposalError("Resource is not in the canonical field allowlist.")
    if not isinstance(observed_profile, dict) or not isinstance(observed_profile.get("fields"), list):
        raise MappingProposalError("An observed schema profile is required.")
    observed = {
        item.get("path") for item in observed_profile["fields"]
        if isinstance(item, dict) and isinstance(item.get("path"), str)
    }
    if not isinstance(mappings, dict):
        raise MappingProposalError("Mappings must be a canonical-field to observed-path object.")
    cleaned: dict[str, str] = {}
    used_paths: set[str] = set()
    allowed = RESOURCE_FIELDS[resource]
    for target, source_path in mappings.items():
        if target not in allowed:
            raise MappingProposalError(f"Canonical field {target!r} is not allowed for {resource}.")
        if not isinstance(source_path, str) or source_path not in observed:
            raise MappingProposalError(f"Source path for {target!r} was not observed in this payload.")
        if source_path in used_paths:
            raise MappingProposalError("One observed source path cannot be assigned to multiple canonical fields.")
        cleaned[target] = source_path
        used_paths.add(source_path)
    if not cleaned:
        raise MappingProposalError("At least one explicit field mapping is required.")
    if operator_approved and not reviewer.strip():
        raise MappingProposalError("Reviewer identity is required when approval is checked.")
    return {
        "proposal_version": "1.0",
        "source": {"source_id": source_id, "route": route},
        "target": {"resource": resource, "schema_version": "canonical-1.0"},
        "observed_source_paths": sorted(observed),
        "mappings": [{"canonical_field": key, "observed_source_path": value}
                     for key, value in sorted(cleaned.items())],
        "review": {
            "status": "approved_for_separate_implementation_review" if operator_approved else "pending_operator_review",
            "reviewer": reviewer.strip() if operator_approved else "",
            "note": review_note.strip(),
        },
        "canonicalization_performed": False,
        "source_modified": False,
        "notice": (
            "This is a mapping proposal only. It does not transform or import source records. "
            "Field-name/type observation does not establish financial meaning, units, currency, "
            "timestamp semantics, identifiers, completeness, provenance or accuracy. "
            "Approval does not authorize production ingestion; a separately tested adapter is required."
        ),
    }
