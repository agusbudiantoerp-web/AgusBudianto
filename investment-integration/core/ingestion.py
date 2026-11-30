from __future__ import annotations

import csv
import io
import json
from typing import Any

from .normalization import NormalizationError, normalize_source_payload


MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 50_000
ALLOWED_SOURCES = {
    "ai_equity_research", "tsfa_master_v15", "quant_terminal",
    "idx_terminal", "pevc_engine",
}
ALLOWED_STATUSES = {"live", "delayed", "historical", "snapshot", "simulated"}
RESOURCE_KEYS = {
    "instruments": ("instrument_id",),
    "market-bars": ("instrument_id", "timestamp"),
    "research/signals": ("signal_id",),
    "portfolios/positions": ("portfolio_id", "instrument_id"),
    "portfolios/valuations": ("portfolio_id", "valuation_time"),
}


class ImportError(ValueError):
    """Raised when an uploaded source file cannot be safely imported."""


def import_source_file(
    filename: str,
    content: bytes,
    source_id: str,
    resource: str,
    as_of: str | None = None,
    data_status: str | None = None,
) -> dict[str, Any]:
    """Parse CSV rows or a JSON source envelope and return validated canonical records."""
    if source_id not in ALLOWED_SOURCES:
        raise ImportError("Unknown source application.")
    if resource not in RESOURCE_KEYS:
        raise ImportError("This resource does not yet have a canonical import model.")
    if not isinstance(content, bytes) or not content:
        raise ImportError("Upload is empty.")
    if len(content) > MAX_IMPORT_BYTES:
        raise ImportError("Upload exceeds the 5 MB safety limit.")
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix == "json":
        try:
            payload = json.loads(content.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ImportError("JSON upload must be valid UTF-8 JSON.") from exc
        if not isinstance(payload, dict):
            raise ImportError("JSON upload must contain the complete versioned source envelope.")
        meta = payload.get("meta")
        if not isinstance(meta, dict) or meta.get("source") != source_id:
            raise ImportError("JSON envelope source must exactly match the selected source.")
        if payload.get("schema_version") != "1.0":
            raise ImportError("JSON envelope schema_version must be '1.0'.")
        data = payload.get("data")
        if isinstance(data, list) and len(data) > MAX_IMPORT_ROWS:
            raise ImportError("Upload exceeds the 50,000-record limit.")
        if data is None or isinstance(data, (str, int, float, bool)):
            raise ImportError("JSON envelope data must contain object record(s).")

    elif suffix == "csv":
        if not as_of or data_status not in ALLOWED_STATUSES:
            raise ImportError("CSV import requires an explicit timezone-aware as_of and allowed data status.")
        try:
            text = content.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            if not reader.fieldnames:
                raise ImportError("CSV must include a header row.")
            missing = set(RESOURCE_KEYS[resource]) - set(reader.fieldnames)
            if missing:
                raise ImportError("CSV is missing required columns: " + ", ".join(sorted(missing)))
            rows = list(reader)
        except UnicodeDecodeError as exc:
            raise ImportError("CSV upload must use UTF-8 encoding.") from exc
        if not rows:
            raise ImportError("CSV contains no data rows.")
        if len(rows) > MAX_IMPORT_ROWS:
            raise ImportError("Upload exceeds the 50,000-record limit.")
        payload = {
            "schema_version": "1.0",
            "data": rows,
            "meta": {"source": source_id, "as_of": as_of, "data_status": data_status},
        }
    else:
        raise ImportError("Only CSV and JSON files are supported.")

    try:
        result = normalize_source_payload(source_id, resource, payload)
    except NormalizationError as exc:
        raise ImportError(str(exc)) from exc

    keys = RESOURCE_KEYS[resource]
    seen = set()
    for index, row in enumerate(result["records"]):
        identity = tuple(row[key] for key in keys)
        if identity in seen:
            raise ImportError(f"Duplicate record key at row {index + 1}: {identity}.")
        seen.add(identity)
    result["import_file"] = filename
    result["import_mode"] = "json_envelope" if suffix == "json" else "csv_with_operator_provenance"
    result["record_count"] = len(result["records"])
    result["limitations"] += " Imported files are processed in session memory only; no upstream or persistent database writes occur."
    return result
