from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from .analytics import AnalyticsError, portfolio_snapshot


def consolidate_fund_exposure(
    position_rows: list[dict[str, Any]],
    price_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Consolidate multiple funds without adding values across currencies.

    Each portfolio_id is treated as an independent fund. Holdings are valued using
    the same validated mark contract as portfolio_snapshot. Currency buckets remain
    separate; no FX conversion, fund NAV certification, or legal-entity mapping is implied.
    """
    if not isinstance(position_rows, list) or not position_rows:
        raise AnalyticsError("At least one fund position row is required")
    if not isinstance(price_rows, list):
        raise AnalyticsError("price_rows must be a list")
    if any(not isinstance(row, dict) for row in price_rows):
        raise AnalyticsError("Every market mark must be an object")

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in position_rows:
        if not isinstance(row, dict):
            raise AnalyticsError("Every fund position must be an object")
        fund_id = str(row.get("portfolio_id", "")).strip()
        if not fund_id:
            raise AnalyticsError("Every fund position requires portfolio_id")
        grouped[fund_id].append(row)

    fund_results: list[dict[str, Any]] = []
    currency_totals: dict[str, Decimal] = defaultdict(Decimal)
    issuer_totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    sector_totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for fund_id, rows in sorted(grouped.items()):
        instrument_ids = {str(row.get("instrument_id", "")).strip() for row in rows}
        marks = [row for row in price_rows if str(row.get("instrument_id", "")).strip() in instrument_ids]
        snapshot = portfolio_snapshot(rows, marks)
        currency = snapshot["currency"]
        market_value = Decimal(snapshot["market_value"])
        currency_totals[currency] += market_value
        for holding in snapshot["holdings"]:
            issuer_totals[(currency, holding["ticker"])] += Decimal(holding["market_value"])
        for sector in snapshot["sectors"]:
            sector_totals[(currency, sector["sector"])] += Decimal(sector["market_value"])
        fund_results.append({
            "fund_id": fund_id,
            "currency": currency,
            "market_value": str(market_value),
            "cost_value": snapshot["cost_value"],
            "unrealized_pnl": snapshot["unrealized_pnl"],
            "holding_count": len(snapshot["holdings"]),
            "data_provenance_counts": snapshot["data_provenance_counts"],
            "holdings": snapshot["holdings"],
        })

    currency_exposure = [
        {"currency": currency, "market_value": str(value)}
        for currency, value in sorted(currency_totals.items())
    ]
    issuer_exposure = [
        {"currency": currency, "ticker": ticker, "market_value": str(value),
         "weight_within_currency_pct": str(value / currency_totals[currency] * 100)}
        for (currency, ticker), value in sorted(issuer_totals.items())
    ]
    sector_exposure = [
        {"currency": currency, "sector": sector, "market_value": str(value),
         "weight_within_currency_pct": str(value / currency_totals[currency] * 100)}
        for (currency, sector), value in sorted(sector_totals.items())
    ]
    return {
        "fund_count": len(fund_results),
        "position_count": len(position_rows),
        "funds": fund_results,
        "currency_exposure": currency_exposure,
        "issuer_exposure": issuer_exposure,
        "sector_exposure": sector_exposure,
        "aggregation_boundary": (
            "Exposure is consolidated only within each currency. Values in different currencies "
            "are not added; validated FX rates and legal-entity mapping are not configured."
        ),
        "status": "calculated_unverified",
    }
