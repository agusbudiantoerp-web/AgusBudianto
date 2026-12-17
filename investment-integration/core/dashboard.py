from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any


def _number(value: Any) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")
    return result if result.is_finite() else Decimal("0")


def build_dashboard_summary(datasets: list[dict[str, Any]]) -> dict[str, Any]:
    """Build conservative cross-resource summaries without FX or inferred marks."""
    records_by_resource: dict[str, list[dict[str, Any]]] = defaultdict(list)
    source_ids = set()
    statuses = Counter()
    for dataset in datasets:
        source_ids.add(dataset.get("source_id", "unknown"))
        statuses[dataset.get("data_status", "unknown")] += 1
        resource = dataset.get("resource")
        records = dataset.get("records", [])
        if isinstance(resource, str) and isinstance(records, list):
            records_by_resource[resource].extend(row for row in records if isinstance(row, dict))

    instruments = records_by_resource["instruments"]
    instrument_lookup = {
        row["instrument_id"]: row
        for row in instruments
        if isinstance(row.get("instrument_id"), str)
    }

    signals = records_by_resource["research/signals"]
    direction_counts = Counter(str(row.get("direction", "unknown")).lower() for row in signals)
    signal_scores = [_number(row.get("score")) for row in signals if row.get("score") is not None]
    average_score = (
        sum(signal_scores, Decimal("0")) / len(signal_scores)
        if signal_scores else None
    )

    bars_by_instrument: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in records_by_resource["market-bars"]:
        if isinstance(row.get("instrument_id"), str):
            bars_by_instrument[row["instrument_id"]].append(row)
    latest_marks = []
    for instrument_id, bars in sorted(bars_by_instrument.items()):
        latest = max(bars, key=lambda row: str(row.get("timestamp", "")))
        instrument = instrument_lookup.get(instrument_id, {})
        latest_marks.append({
            "instrument_id": instrument_id,
            "ticker": instrument.get("ticker", instrument_id),
            "timestamp": latest.get("timestamp"),
            "close": latest.get("close"),
            "currency": latest.get("currency"),
            "data_status": latest.get("data_status", "unknown"),
            "source": latest.get("source"),
        })

    position_buckets: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for row in records_by_resource["portfolios/positions"]:
        key = (str(row.get("portfolio_id", "unknown")), str(row.get("currency", "unknown")))
        position_buckets[key] += _number(row.get("quantity")) * _number(row.get("cost_basis"))
    cost_exposure = [
        {"portfolio_id": portfolio_id, "currency": currency, "cost_basis_exposure": str(amount)}
        for (portfolio_id, currency), amount in sorted(position_buckets.items())
    ]

    valuations = records_by_resource["portfolios/valuations"]
    valuation_rows = [{
        "portfolio_id": row.get("portfolio_id"),
        "valuation_time": row.get("valuation_time"),
        "nav": row.get("nav"),
        "cash": row.get("cash"),
        "currency": row.get("currency"),
        "reconciliation_status": row.get("reconciliation_status", "unverified"),
    } for row in valuations]

    return {
        "dataset_count": len(datasets),
        "record_count": sum(len(rows) for rows in records_by_resource.values()),
        "source_count": len(source_ids),
        "provenance_dataset_counts": dict(sorted(statuses.items())),
        "instrument_count": len(instrument_lookup),
        "signal_count": len(signals),
        "signal_direction_counts": dict(sorted(direction_counts.items())),
        "average_signal_score": str(average_score) if average_score is not None else None,
        "latest_market_marks": latest_marks,
        "portfolio_cost_basis_exposure": cost_exposure,
        "portfolio_valuations": valuation_rows,
        "limitations": [
            "No FX conversion or cross-currency aggregation is performed.",
            "Cost-basis exposure is not market value or NAV.",
            "Latest imported market bars are not assumed to be live or current.",
            "Portfolio valuations remain unverified unless their source explicitly provides another status.",
            "Cross-source instrument matches use exact instrument_id only.",
        ],
    }
