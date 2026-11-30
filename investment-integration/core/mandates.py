from __future__ import annotations

import math
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any

from .analytics import AnalyticsError


_ALLOWED_TYPES = {"issuer", "sector", "currency"}


def evaluate_fund_mandates(
    exposure_report: dict[str, Any],
    mandate_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate fund-specific issuer, sector and currency concentration limits.

    Limits are measured against each fund's own market value and currency.
    No cross-currency aggregation or FX conversion is performed.
    """
    if not isinstance(exposure_report, dict) or not isinstance(exposure_report.get("funds"), list):
        raise AnalyticsError("A valid multi-fund exposure report is required")
    if not isinstance(mandate_rows, list) or not mandate_rows:
        raise AnalyticsError("At least one mandate row is required")

    funds = {str(f.get("fund_id", "")).strip(): f for f in exposure_report["funds"]}
    if not funds or "" in funds:
        raise AnalyticsError("Exposure report contains an invalid fund identifier")

    normalized: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for row in mandate_rows:
        if not isinstance(row, dict):
            raise AnalyticsError("Every mandate must be an object")
        fund_id = str(row.get("fund_id", "")).strip()
        limit_type = str(row.get("limit_type", "")).strip().lower()
        limit_key = str(row.get("limit_key", "")).strip()
        if fund_id not in funds:
            raise AnalyticsError(f"Mandate references unknown fund: {fund_id or '(blank)'}")
        if limit_type not in _ALLOWED_TYPES:
            raise AnalyticsError("limit_type must be issuer, sector or currency")
        if not limit_key:
            raise AnalyticsError("Every mandate requires limit_key")
        key = (fund_id, limit_type, limit_key.casefold())
        if key in seen:
            raise AnalyticsError(f"Duplicate mandate: {fund_id}/{limit_type}/{limit_key}")
        seen.add(key)
        try:
            raw_limit = row.get("max_weight_pct")
            if isinstance(raw_limit, bool):
                raise ValueError
            limit = Decimal(str(raw_limit))
        except (InvalidOperation, ValueError, TypeError):
            raise AnalyticsError("max_weight_pct must be a finite number between 0 and 100")
        if not limit.is_finite() or limit < 0 or limit > 100:
            raise AnalyticsError("max_weight_pct must be a finite number between 0 and 100")
        normalized.append({
            "fund_id": fund_id,
            "limit_type": limit_type,
            "limit_key": limit_key,
            "max_weight_pct": limit,
        })

    exposures: dict[tuple[str, str, str], Decimal] = defaultdict(Decimal)
    denominators: dict[tuple[str, str], Decimal] = {}
    for fund_id, fund in funds.items():
        try:
            fund_value = Decimal(str(fund["market_value"]))
        except (KeyError, InvalidOperation, ValueError, TypeError):
            raise AnalyticsError(f"Fund {fund_id} has an invalid market value")
        if not fund_value.is_finite() or fund_value <= 0:
            raise AnalyticsError(f"Fund {fund_id} market value must be positive and finite")
        denominators[(fund_id, "issuer")] = fund_value
        denominators[(fund_id, "sector")] = fund_value
        currency = str(fund.get("currency", "")).strip()
        if not currency:
            raise AnalyticsError(f"Fund {fund_id} has no reporting currency")
        denominators[(fund_id, "currency")] = fund_value
        holdings = fund.get("holdings", [])
        if not isinstance(holdings, list):
            raise AnalyticsError(f"Fund {fund_id} holdings must be a list")
        for holding in holdings:
            if not isinstance(holding, dict):
                raise AnalyticsError(f"Fund {fund_id} contains an invalid holding")
            try:
                value = Decimal(str(holding["market_value"]))
            except (KeyError, InvalidOperation, ValueError, TypeError):
                raise AnalyticsError(f"Fund {fund_id} contains an invalid holding value")
            if not value.is_finite() or value < 0:
                raise AnalyticsError(f"Fund {fund_id} contains a negative or non-finite holding value")
            ticker = str(holding.get("ticker", "")).strip()
            sector = str(holding.get("sector", "Unclassified")).strip() or "Unclassified"
            if ticker:
                exposures[(fund_id, "issuer", ticker.casefold())] += value
            exposures[(fund_id, "sector", sector.casefold())] += value
        exposures[(fund_id, "currency", currency.casefold())] = fund_value

    results = []
    for mandate in normalized:
        fund_id, limit_type, limit_key = mandate["fund_id"], mandate["limit_type"], mandate["limit_key"]
        actual_value = exposures.get((fund_id, limit_type, limit_key.casefold()), Decimal("0"))
        denominator = denominators[(fund_id, limit_type)]
        actual_pct = actual_value / denominator * Decimal("100")
        limit = mandate["max_weight_pct"]
        breach = actual_pct > limit
        results.append({
            "fund_id": fund_id,
            "limit_type": limit_type,
            "limit_key": limit_key,
            "actual_weight_pct": str(actual_pct.quantize(Decimal("0.0001"))),
            "max_weight_pct": str(limit),
            "status": "BREACH" if breach else "PASS",
            "excess_weight_pct": str((actual_pct - limit).quantize(Decimal("0.0001"))) if breach else "0",
        })

    breaches = [row for row in results if row["status"] == "BREACH"]
    return {
        "status": "BREACH" if breaches else "PASS",
        "mandate_count": len(results),
        "breach_count": len(breaches),
        "results": results,
        "methodology": (
            "Each limit is evaluated against its named fund's own market value. "
            "Issuer and sector weights are calculated per fund; currency limits refer "
            "to that fund's reporting currency. No FX conversion or cross-fund netting."
        ),
        "decision_boundary": (
            "Configured concentration monitoring only. A PASS does not establish "
            "investment suitability, legal compliance, liquidity, counterparty risk or "
            "regulatory mandate compliance."
        ),
    }
