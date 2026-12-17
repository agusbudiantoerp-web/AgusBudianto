from __future__ import annotations

import csv
import io
import math
import statistics
from datetime import datetime
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any


class AnalyticsError(ValueError):
    """Raised when imported portfolio or fund data is incomplete or inconsistent."""


def _d(value: Any, field: str, *, positive: bool = False, non_negative: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise AnalyticsError(f"{field} must be numeric") from exc
    if not result.is_finite():
        raise AnalyticsError(f"{field} must be finite")
    if positive and result <= 0:
        raise AnalyticsError(f"{field} must be greater than zero")
    if non_negative and result < 0:
        raise AnalyticsError(f"{field} cannot be negative")
    return result


def parse_csv_upload(content: bytes, required_columns: set[str]) -> list[dict[str, str]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AnalyticsError("CSV must be UTF-8 encoded") from exc
    reader = csv.DictReader(io.StringIO(text))
    headers = set(reader.fieldnames or [])
    missing = required_columns - headers
    if missing:
        raise AnalyticsError("Missing required CSV columns: " + ", ".join(sorted(missing)))
    rows = [{str(k): (v or "").strip() for k, v in row.items() if k is not None} for row in reader]
    if not rows:
        raise AnalyticsError("CSV contains a header but no data rows")
    return rows


def portfolio_snapshot(position_rows: list[dict[str, Any]], price_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Value one-currency portfolio positions against explicit price marks; no FX is implied."""
    prices: dict[str, dict[str, Any]] = {}
    for row in price_rows:
        instrument = str(row.get("instrument_id", "")).strip()
        if not instrument:
            raise AnalyticsError("Every price row requires instrument_id")
        if instrument in prices:
            raise AnalyticsError(f"Duplicate price mark for {instrument}")
        price = _d(row.get("price"), f"{instrument}.price", non_negative=True)
        currency = str(row.get("currency", "")).strip().upper()
        status = str(row.get("data_status", "")).strip().lower()
        as_of = str(row.get("as_of", "")).strip()
        source = str(row.get("source", "")).strip()
        if not currency or not source or not as_of:
            raise AnalyticsError(f"{instrument} price mark requires currency, as_of and source")
        try:
            parsed_as_of = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
        except ValueError as exc:
            raise AnalyticsError(f"{instrument} as_of must be ISO-8601") from exc
        if parsed_as_of.tzinfo is None:
            raise AnalyticsError(f"{instrument} as_of must include a timezone")
        if status not in {"live", "delayed", "historical", "snapshot", "simulated"}:
            raise AnalyticsError(f"{instrument} has unsupported data_status")
        prices[instrument] = {**row, "price_value": price, "currency_value": currency, "status_value": status}

    output = []
    currencies: set[str] = set()
    portfolios: set[str] = set()
    total_market = Decimal("0")
    total_cost = Decimal("0")
    sector_values: dict[str, Decimal] = defaultdict(Decimal)
    provenance: dict[str, int] = defaultdict(int)
    for row in position_rows:
        portfolio = str(row.get("portfolio_id", "")).strip()
        instrument = str(row.get("instrument_id", "")).strip()
        ticker = str(row.get("ticker", "")).strip().upper()
        if not portfolio or not instrument or not ticker:
            raise AnalyticsError("Each position requires portfolio_id, instrument_id and ticker")
        if instrument not in prices:
            raise AnalyticsError(f"Missing price mark for {instrument}")
        qty = _d(row.get("quantity"), f"{ticker}.quantity", positive=True)
        cost = _d(row.get("cost_basis"), f"{ticker}.cost_basis", non_negative=True)
        mark = prices[instrument]
        currency = str(row.get("currency", "")).strip().upper()
        if not currency or currency != mark["currency_value"]:
            raise AnalyticsError(f"Currency mismatch for {ticker}; FX conversion is not performed")
        currencies.add(currency)
        portfolios.add(portfolio)
        market_value = qty * mark["price_value"]
        cost_value = qty * cost
        pnl = market_value - cost_value
        total_market += market_value
        total_cost += cost_value
        sector = str(row.get("sector", "")).strip() or "Unclassified"
        sector_values[sector] += market_value
        provenance[mark["status_value"]] += 1
        output.append({
            "portfolio_id": portfolio, "ticker": ticker, "instrument_id": instrument,
            "quantity": str(qty), "currency": currency, "sector": sector,
            "mark_price": str(mark["price_value"]), "market_value": str(market_value),
            "cost_value": str(cost_value), "unrealized_pnl": str(pnl),
            "weight_pct": "0" if total_market == 0 else str((market_value / total_market) * 100),
            "price_as_of": str(mark.get("as_of", "")), "price_source": str(mark.get("source", "")),
            "data_status": mark["status_value"],
        })

    if len(portfolios) != 1:
        raise AnalyticsError("Upload exactly one portfolio per snapshot")
    if len(currencies) != 1:
        raise AnalyticsError("Mixed-currency portfolio detected; configure validated FX conversion first")
    if total_market <= 0:
        raise AnalyticsError("Total portfolio market value must be greater than zero")
    for item in output:
        item["weight_pct"] = str(Decimal(item["market_value"]) / total_market * 100)
    sectors = [
        {"sector": name, "market_value": str(value), "weight_pct": str(value / total_market * 100)}
        for name, value in sorted(sector_values.items(), key=lambda item: item[1], reverse=True)
    ]
    return {
        "portfolio_id": next(iter(portfolios)),
        "currency": next(iter(currencies)),
        "market_value": str(total_market),
        "cost_value": str(total_cost),
        "unrealized_pnl": str(total_market - total_cost),
        "holdings": output,
        "sectors": sectors,
        "data_provenance_counts": dict(provenance),
    }


def calculate_return_risk(return_rows: list[dict[str, Any]], risk_free_rate_annual: float = 0.0) -> dict[str, float | int]:
    """Calculate descriptive historical risk from decimal daily returns (0.01 = +1%)."""
    if not math.isfinite(risk_free_rate_annual) or risk_free_rate_annual <= -1:
        raise AnalyticsError("risk_free_rate_annual must be finite and greater than -100%")
    if len(return_rows) < 2:
        raise AnalyticsError("At least two daily return observations are required")
    parsed: list[tuple[str, float]] = []
    for row in return_rows:
        date = str(row.get("date", "")).strip()
        if not date:
            raise AnalyticsError("Every return row requires date")
        try:
            value = float(row.get("daily_return"))
        except (TypeError, ValueError) as exc:
            raise AnalyticsError(f"Invalid daily_return on {date}") from exc
        if not math.isfinite(value) or value <= -1:
            raise AnalyticsError(f"daily_return on {date} must be finite and greater than -100%")
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError as exc:
            raise AnalyticsError(f"date must use YYYY-MM-DD format: {date}") from exc
        parsed.append((date, value))
    parsed.sort(key=lambda item: item[0])
    if len({date for date, _ in parsed}) != len(parsed):
        raise AnalyticsError("Duplicate return dates are not allowed")
    values = [value for _, value in parsed]
    wealth = 1.0
    peak = 1.0
    max_drawdown = 0.0
    for value in values:
        wealth *= 1 + value
        peak = max(peak, wealth)
        max_drawdown = max(max_drawdown, (peak - wealth) / peak)
    mean_daily = statistics.mean(values)
    daily_vol = statistics.stdev(values)
    annual_vol = daily_vol * math.sqrt(252)
    annual_return = wealth ** (252 / len(values)) - 1
    daily_rf = risk_free_rate_annual / 252
    sharpe = ((mean_daily - daily_rf) / daily_vol * math.sqrt(252)) if daily_vol else 0.0
    downside = [min(value - daily_rf, 0.0) for value in values]
    downside_deviation = math.sqrt(sum(value * value for value in downside) / len(downside)) * math.sqrt(252)
    sortino = ((mean_daily - daily_rf) * 252 / downside_deviation) if downside_deviation else 0.0
    calmar = annual_return / max_drawdown if max_drawdown else 0.0
    ordered = sorted(values)
    cutoff = max(1, math.ceil(len(ordered) * 0.05))
    tail = ordered[:cutoff]
    var_95 = max(0.0, -tail[-1])
    cvar_95 = max(0.0, -statistics.mean(tail))
    return {
        "observations": len(values), "annualized_return": annual_return,
        "annualized_volatility": annual_vol, "sharpe_ratio": sharpe,
        "sortino_ratio": sortino, "downside_deviation": downside_deviation,
        "calmar_ratio": calmar, "positive_day_ratio": sum(value > 0 for value in values) / len(values),
        "best_day": max(values), "worst_day": min(values),
        "max_drawdown": max_drawdown, "historical_var_95": var_95,
        "historical_cvar_95": cvar_95, "ending_growth_of_1": wealth,
    }


def reconcile_nav(opening_nav: Any, event_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Period NAV bridge. Amounts are positive magnitudes; event_type determines sign."""
    opening = _d(opening_nav, "opening_nav", non_negative=True)
    signs = {
        "subscription": 1, "redemption": -1, "realized_pnl": 1,
        "unrealized_pnl": 1, "realized_loss": -1, "unrealized_loss": -1,
        "income": 1, "expense": -1,
    }
    totals: dict[str, Decimal] = defaultdict(Decimal)
    seen: set[str] = set()
    currencies: set[str] = set()
    for row in event_rows:
        event_id = str(row.get("event_id", "")).strip()
        event_type = str(row.get("event_type", "")).strip().lower()
        if not event_id or event_id in seen:
            raise AnalyticsError("Each NAV event requires a unique event_id")
        seen.add(event_id)
        if event_type not in signs:
            raise AnalyticsError(f"Unsupported NAV event_type: {event_type}")
        amount = _d(row.get("amount"), f"{event_id}.amount", non_negative=True)
        effective_at = str(row.get("effective_at", "")).strip()
        source = str(row.get("source", "")).strip()
        currency = str(row.get("currency", "")).strip().upper()
        if not effective_at or not source or not currency:
            raise AnalyticsError(f"{event_id} requires effective_at, source and currency")
        currencies.add(currency)
        if len(currencies) > 1:
            raise AnalyticsError("NAV events must use one currency; FX conversion is not performed")
        try:
            parsed_at = datetime.fromisoformat(effective_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise AnalyticsError(f"{event_id}.effective_at must be ISO-8601") from exc
        if parsed_at.tzinfo is None:
            raise AnalyticsError(f"{event_id}.effective_at must include a timezone")
        totals[event_type] += amount * signs[event_type]
    net_movement = sum(totals.values(), Decimal("0"))
    closing = opening + net_movement
    if closing < 0:
        raise AnalyticsError("Closing NAV cannot be negative; investigate source events")
    return {
        "opening_nav": str(opening),
        "subscriptions": str(totals["subscription"]),
        "redemptions": str(-totals["redemption"]),
        "realized_pnl": str(totals["realized_pnl"]),
        "unrealized_pnl": str(totals["unrealized_pnl"]),
        "realized_losses": str(-totals["realized_loss"]),
        "unrealized_losses": str(-totals["unrealized_loss"]),
        "income": str(totals["income"]),
        "expenses": str(-totals["expense"]),
        "net_movement": str(net_movement),
        "closing_nav": str(closing),
        "event_count": len(event_rows),
        "reconciliation_status": "calculated_unverified",
    }




def calculate_unitized_nav(
    opening_nav: Any,
    opening_units: Any,
    event_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Calculate an illustrative unitized NAV ledger using event-time unit prices.

    Subscriptions issue units and redemptions cancel units at the pre-event NAV/unit.
    P&L, income and expense events change NAV but not units. This is not official
    fund accounting: fees, equalization, swing pricing, tax and multi-class units
    are intentionally outside this calculation.
    """
    nav = _d(opening_nav, "opening_nav", positive=True)
    units = _d(opening_units, "opening_units", positive=True)
    opening_nav_value = nav
    opening_units_value = units
    allowed = {
        "subscription": "capital_in",
        "redemption": "capital_out",
        "realized_pnl": "nav_increase",
        "unrealized_pnl": "nav_increase",
        "realized_loss": "nav_decrease",
        "unrealized_loss": "nav_decrease",
        "income": "nav_increase",
        "expense": "nav_decrease",
    }
    seen: set[str] = set()
    parsed_events: list[tuple[datetime, str, dict[str, Any]]] = []
    for row in event_rows:
        event_id = str(row.get("event_id", "")).strip()
        event_type = str(row.get("event_type", "")).strip().lower()
        if not event_id or event_id in seen:
            raise AnalyticsError("Each unitized NAV event requires a unique event_id")
        seen.add(event_id)
        if event_type not in allowed:
            raise AnalyticsError(f"Unsupported unitized NAV event_type: {event_type}")
        amount = _d(row.get("amount"), f"{event_id}.amount", positive=True)
        effective_at = str(row.get("effective_at", "")).strip()
        source = str(row.get("source", "")).strip()
        currency = str(row.get("currency", "")).strip().upper()
        if not effective_at or not source or not currency:
            raise AnalyticsError(f"{event_id} requires effective_at, source and currency")
        try:
            parsed_at = datetime.fromisoformat(effective_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise AnalyticsError(f"{event_id}.effective_at must be ISO-8601") from exc
        if parsed_at.tzinfo is None:
            raise AnalyticsError(f"{event_id}.effective_at must include a timezone")
        parsed_events.append((parsed_at, event_id, {
            "event_id": event_id, "event_type": event_type, "amount": amount,
            "source": source, "currency": currency, "effective_at": effective_at,
        }))

    currencies = {event[2]["currency"] for event in parsed_events}
    if len(currencies) > 1:
        raise AnalyticsError("Unitized NAV events must use one currency; FX conversion is not performed")

    ledger = []
    for _, event_id, event in sorted(parsed_events, key=lambda item: (item[0], item[1])):
        event_type = event["event_type"]
        amount = event["amount"]
        unit_price_before = nav / units
        units_delta = Decimal("0")
        if event_type == "subscription":
            units_delta = amount / unit_price_before
            nav += amount
            units += units_delta
            nav_delta = amount
        elif event_type == "redemption":
            if amount > nav:
                raise AnalyticsError(f"{event_id} redemption exceeds available NAV")
            units_delta = -(amount / unit_price_before)
            if abs(units_delta) > units:
                raise AnalyticsError(f"{event_id} redemption exceeds outstanding units")
            nav -= amount
            units += units_delta
            nav_delta = -amount
        elif allowed[event_type] == "nav_increase":
            nav += amount
            nav_delta = amount
        else:
            nav -= amount
            nav_delta = -amount
        if nav <= 0 or units <= 0:
            raise AnalyticsError(f"{event_id} leaves NAV or outstanding units at zero or below")
        ledger.append({
            **{k: v for k, v in event.items() if k != "amount"},
            "amount": str(amount),
            "unit_price_before": str(unit_price_before),
            "units_delta": str(units_delta),
            "nav_delta": str(nav_delta),
            "closing_nav_after_event": str(nav),
            "units_outstanding_after_event": str(units),
            "nav_per_unit_after_event": str(nav / units),
        })

    closing_price = nav / units
    return {
        "opening_nav": str(opening_nav_value),
        "opening_units": str(opening_units_value),
        "opening_nav_per_unit": str(opening_nav_value / opening_units_value),
        "closing_nav": str(nav),
        "closing_units": str(units),
        "closing_nav_per_unit": str(closing_price),
        "unit_price_return_pct": format(((closing_price / (opening_nav_value / opening_units_value) - 1) * 100).normalize(), "f"),
        "event_count": len(ledger),
        "ledger": ledger,
        "reconciliation_status": "calculated_unverified",
        "methodology": "Illustrative event-time unitization: subscriptions issue and redemptions cancel units at pre-event NAV/unit; P&L, income and expenses affect NAV only. Excludes fees, equalization, swing pricing, tax, multi-class units and independent reconciliation.",
    }


def calculate_relative_risk(
    portfolio_rows: list[dict[str, Any]],
    benchmark_rows: list[dict[str, Any]],
) -> dict[str, float | int]:
    """Compare portfolio and benchmark daily decimal returns on matching dates."""
    def series(rows: list[dict[str, Any]], label: str) -> dict[str, float]:
        if len(rows) < 2:
            raise AnalyticsError(f"{label} requires at least two observations")
        output: dict[str, float] = {}
        for row in rows:
            date = str(row.get("date", "")).strip()
            if not date:
                raise AnalyticsError(f"{label} contains a row without date")
            try:
                datetime.strptime(date, "%Y-%m-%d")
                value = float(row.get("daily_return"))
            except (TypeError, ValueError) as exc:
                raise AnalyticsError(f"{label} has an invalid date or daily_return on {date}") from exc
            if not math.isfinite(value) or value <= -1:
                raise AnalyticsError(f"{label} daily_return on {date} must be finite and greater than -100%")
            if date in output:
                raise AnalyticsError(f"{label} contains duplicate date {date}")
            output[date] = value
        return output

    portfolio = series(portfolio_rows, "Portfolio returns")
    benchmark = series(benchmark_rows, "Benchmark returns")
    dates = sorted(set(portfolio) & set(benchmark))
    if len(dates) < 2:
        raise AnalyticsError("Portfolio and benchmark must share at least two return dates")
    p = [portfolio[date] for date in dates]
    b = [benchmark[date] for date in dates]
    active = [pv - bv for pv, bv in zip(p, b)]
    benchmark_variance = statistics.variance(b)
    portfolio_variance = statistics.variance(p)
    beta = statistics.covariance(p, b) / benchmark_variance if benchmark_variance else 0.0
    correlation = statistics.correlation(p, b) if benchmark_variance and portfolio_variance else 0.0
    tracking_error = statistics.stdev(active) * math.sqrt(252)
    information_ratio = statistics.mean(active) * 252 / tracking_error if tracking_error else 0.0

    def annualized(values: list[float]) -> float:
        growth = math.prod(1 + value for value in values)
        return growth ** (252 / len(values)) - 1

    up = [index for index, value in enumerate(b) if value > 0]
    down = [index for index, value in enumerate(b) if value < 0]
    up_capture = (
        statistics.mean(p[index] for index in up) / statistics.mean(b[index] for index in up)
        if up and statistics.mean(b[index] for index in up) else 0.0
    )
    down_capture = (
        statistics.mean(p[index] for index in down) / statistics.mean(b[index] for index in down)
        if down and statistics.mean(b[index] for index in down) else 0.0
    )
    return {
        "observations": len(dates),
        "unmatched_portfolio_dates": len(set(portfolio) - set(benchmark)),
        "unmatched_benchmark_dates": len(set(benchmark) - set(portfolio)),
        "beta": beta,
        "correlation": correlation,
        "r_squared": correlation * correlation,
        "annualized_active_return": annualized(p) - annualized(b),
        "tracking_error": tracking_error,
        "information_ratio": information_ratio,
        "up_capture": up_capture,
        "down_capture": down_capture,
    }


def evaluate_portfolio_limits(
    snapshot: dict[str, Any],
    risk_metrics: dict[str, Any] | None = None,
    *,
    max_position_weight_pct: float = 20.0,
    max_sector_weight_pct: float = 35.0,
    max_drawdown_pct: float = 20.0,
    max_annual_volatility_pct: float = 30.0,
) -> dict[str, Any]:
    """Evaluate operator-configured portfolio thresholds; this is not regulatory compliance."""
    limits = {
        "max_position_weight_pct": max_position_weight_pct,
        "max_sector_weight_pct": max_sector_weight_pct,
        "max_drawdown_pct": max_drawdown_pct,
        "max_annual_volatility_pct": max_annual_volatility_pct,
    }
    for name, value in limits.items():
        if not math.isfinite(float(value)) or float(value) <= 0:
            raise AnalyticsError(f"{name} must be a finite value greater than zero")
    breaches: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    for holding in snapshot.get("holdings", []):
        actual = float(holding.get("weight_pct", 0))
        if actual > max_position_weight_pct:
            breaches.append({
                "control": "single_position_weight",
                "scope": str(holding.get("ticker", "unknown")),
                "actual_pct": actual,
                "limit_pct": max_position_weight_pct,
            })
        if holding.get("data_status") in {"simulated", "historical"}:
            warnings.append({
                "control": "price_data_quality",
                "scope": str(holding.get("ticker", "unknown")),
                "data_status": holding.get("data_status"),
            })
    for sector in snapshot.get("sectors", []):
        actual = float(sector.get("weight_pct", 0))
        if actual > max_sector_weight_pct:
            breaches.append({
                "control": "sector_concentration",
                "scope": str(sector.get("sector", "Unclassified")),
                "actual_pct": actual,
                "limit_pct": max_sector_weight_pct,
            })
    evaluated_risk = []
    if risk_metrics is not None:
        checks = [
            ("maximum_drawdown", float(risk_metrics.get("max_drawdown", 0)) * 100, max_drawdown_pct),
            ("annualized_volatility", float(risk_metrics.get("annualized_volatility", 0)) * 100, max_annual_volatility_pct),
        ]
        for name, actual, limit in checks:
            evaluated_risk.append(name)
            if actual > limit:
                breaches.append({
                    "control": name,
                    "scope": "portfolio",
                    "actual_pct": actual,
                    "limit_pct": limit,
                })
    return {
        "status": "BREACH" if breaches else "WITHIN_CONFIGURED_LIMITS",
        "breach_count": len(breaches),
        "warning_count": len(warnings),
        "breaches": breaches,
        "warnings": warnings,
        "risk_metrics_evaluated": evaluated_risk,
        "limits": limits,
        "disclaimer": "Operator-configured monitoring only; not a regulatory, mandate or investment suitability determination.",
    }


def calculate_sector_stress(
    snapshot: dict[str, Any],
    shock_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Apply transparent sector price shocks to a single-currency snapshot."""
    if not shock_rows:
        raise AnalyticsError("At least one sector shock is required")
    market_value = _d(snapshot.get("market_value"), "market_value", positive=True)
    currency = str(snapshot.get("currency", "")).strip().upper()
    if not currency:
        raise AnalyticsError("Portfolio snapshot requires a reporting currency")
    holdings = snapshot.get("holdings", [])
    if not holdings:
        raise AnalyticsError("Portfolio snapshot has no holdings")
    scenarios: dict[str, dict[str, float]] = defaultdict(dict)
    for row in shock_rows:
        scenario = str(row.get("scenario", "")).strip()
        sector = str(row.get("sector", "")).strip()
        if not scenario or not sector:
            raise AnalyticsError("Every shock row requires scenario and sector")
        try:
            shock = float(row.get("shock_pct"))
        except (TypeError, ValueError) as exc:
            raise AnalyticsError(f"Invalid shock_pct for {scenario}/{sector}") from exc
        if not math.isfinite(shock) or shock < -100 or shock > 500:
            raise AnalyticsError("shock_pct must be between -100 and +500")
        if sector in scenarios[scenario]:
            raise AnalyticsError(f"Duplicate sector shock for {scenario}/{sector}")
        scenarios[scenario][sector] = shock / 100.0
    results = []
    for scenario, shocks in sorted(scenarios.items()):
        impact = Decimal("0")
        contributors = []
        for holding in holdings:
            sector = str(holding.get("sector", "")).strip() or "Unclassified"
            value = _d(holding.get("market_value"), f"{holding.get('ticker', 'holding')}.market_value", non_negative=True)
            shock = shocks.get(sector, 0.0)
            pnl = value * Decimal(str(shock))
            impact += pnl
            contributors.append({
                "ticker": str(holding.get("ticker", "unknown")),
                "sector": sector,
                "shock_pct": shock * 100,
                "estimated_pnl": str(pnl),
            })
        stressed_nav = market_value + impact
        results.append({
            "scenario": scenario,
            "currency": currency,
            "base_nav": str(market_value),
            "estimated_pnl": str(impact),
            "stressed_nav": str(stressed_nav),
            "portfolio_return_pct": float(impact / market_value * 100),
            "contributors": sorted(contributors, key=lambda item: Decimal(item["estimated_pnl"])),
            "unshocked_sectors_assumed": "0% price move",
        })
    return {
        "scenario_count": len(results),
        "results": results,
        "methodology": "Static first-order sector price shocks applied to current marked market values; no correlations, liquidity, convexity, FX, derivatives, flows or rebalancing are modeled.",
        "status": "ILLUSTRATIVE_STRESS_NOT_FORECAST",
    }
