from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from .contracts import (
    ContractError,
    Instrument,
    MarketBar,
    PortfolioPosition,
    PortfolioValuation,
    ResearchSignal,
    to_payload,
)


RESOURCE_MODELS: dict[str, Callable[[dict[str, Any]], Any]] = {
    "instruments": Instrument.from_dict,
    "market-bars": MarketBar.from_dict,
    "portfolios/positions": PortfolioPosition.from_dict,
    "portfolios/valuations": PortfolioValuation.from_dict,
    "research/signals": ResearchSignal.from_dict,
}


class NormalizationError(ValueError):
    """Raised when a source record cannot be normalized to a canonical model."""


def normalize_source_payload(source_id: str, resource: str, envelope: dict[str, Any]) -> dict[str, Any]:
    """Normalize a validated source envelope into strict canonical records.

    Source identity and as-of provenance are inherited from the validated envelope.
    Existing record-level source/status fields, when present, must agree.
    """
    if resource not in RESOURCE_MODELS:
        raise NormalizationError(f"Resource {resource!r} has no canonical normalization model.")
    if not isinstance(envelope, dict) or not isinstance(envelope.get("meta"), dict):
        raise NormalizationError("A validated source envelope is required.")
    if envelope.get("schema_version") != "1.0":
        raise NormalizationError("Envelope schema_version must be '1.0'.")
    meta = envelope["meta"]
    if meta.get("source") != source_id:
        raise NormalizationError("Envelope source does not match the requested source.")
    if meta.get("data_status") not in {"live", "delayed", "historical", "snapshot", "simulated"}:
        raise NormalizationError("Envelope data_status is not an allowed provenance status.")
    as_of = meta.get("as_of")
    if not isinstance(as_of, str):
        raise NormalizationError("Envelope as_of must be a timezone-aware ISO-8601 datetime.")
    try:
        parsed_as_of = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    except ValueError as exc:
        raise NormalizationError("Envelope as_of must be a timezone-aware ISO-8601 datetime.") from exc
    if parsed_as_of.tzinfo is None:
        raise NormalizationError("Envelope as_of must include a timezone.")
    raw_data = envelope.get("data")
    records = raw_data if isinstance(raw_data, list) else [raw_data]
    if not records or any(not isinstance(row, dict) for row in records):
        raise NormalizationError("Source data must contain one or more object records.")

    model = RESOURCE_MODELS[resource]
    normalized = []
    for index, original in enumerate(records):
        row = dict(original)
        row_source = row.get("source")
        if row_source and row_source != source_id:
            raise NormalizationError(f"Record {index} source conflicts with envelope source.")
        row["source"] = source_id
        if resource == "market-bars":
            status = meta.get("data_status")
            row_status = row.get("data_status")
            if row_status and row_status != status:
                raise NormalizationError(f"Record {index} data_status conflicts with envelope provenance.")
            row["data_status"] = status
        try:
            normalized.append(to_payload(model(row)))
        except (ContractError, TypeError, ValueError, KeyError) as exc:
            raise NormalizationError(f"Record {index} failed {resource} normalization: {exc}") from exc

    return {
        "source_id": source_id,
        "resource": resource,
        "schema_version": "canonical-1.0",
        "as_of": meta["as_of"],
        "data_status": meta["data_status"],
        "record_count": len(normalized),
        "records": normalized,
        "normalization_status": "validated",
        "limitations": "Schema validation does not independently verify economic accuracy, completeness or source entitlement.",
    }
