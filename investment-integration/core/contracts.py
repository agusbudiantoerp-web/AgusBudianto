from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any


class ContractError(ValueError):
    """Raised when a payload violates a canonical data contract."""


def _required_text(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{key} must be a non-empty string")
    return value.strip()


def _iso_datetime(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{field} must be an ISO-8601 datetime string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"{field} is not a valid ISO-8601 datetime") from exc
    if parsed.tzinfo is None:
        raise ContractError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat()


def _decimal(value: Any, field: str, *, allow_negative: bool = False) -> str:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ContractError(f"{field} must be numeric") from exc
    if not number.is_finite():
        raise ContractError(f"{field} must be finite")
    if not allow_negative and number < 0:
        raise ContractError(f"{field} cannot be negative")
    return format(number.normalize(), "f")


@dataclass(frozen=True)
class Instrument:
    instrument_id: str
    ticker: str
    exchange: str
    asset_class: str
    currency: str
    issuer_id: str | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "Instrument":
        return cls(
            instrument_id=_required_text(payload, "instrument_id"),
            ticker=_required_text(payload, "ticker").upper(),
            exchange=_required_text(payload, "exchange").upper(),
            asset_class=_required_text(payload, "asset_class").lower(),
            currency=_required_text(payload, "currency").upper(),
            issuer_id=(str(payload["issuer_id"]).strip() if payload.get("issuer_id") else None),
        )


@dataclass(frozen=True)
class MarketBar:
    instrument_id: str
    timestamp: str
    open: str
    high: str
    low: str
    close: str
    volume: str
    currency: str
    source: str
    is_adjusted: bool
    data_status: str = "unknown"

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "MarketBar":
        if not isinstance(payload.get("is_adjusted"), bool):
            raise ContractError("is_adjusted must be a boolean")
        status = _required_text(payload, "data_status") if payload.get("data_status") else "unknown"
        if status not in {"live", "delayed", "historical", "snapshot", "simulated", "unknown"}:
            raise ContractError("data_status is not a supported provenance status")
        opened = Decimal(_decimal(payload.get("open"), "open"))
        high = Decimal(_decimal(payload.get("high"), "high"))
        low = Decimal(_decimal(payload.get("low"), "low"))
        close = Decimal(_decimal(payload.get("close"), "close"))
        if high < max(opened, low, close):
            raise ContractError("high must be greater than or equal to open, low, and close")
        if low > min(opened, high, close):
            raise ContractError("low must be less than or equal to open, high, and close")
        return cls(
            instrument_id=_required_text(payload, "instrument_id"),
            timestamp=_iso_datetime(payload.get("timestamp"), "timestamp"),
            open=str(opened), high=str(high), low=str(low), close=str(close),
            volume=_decimal(payload.get("volume"), "volume"),
            currency=_required_text(payload, "currency").upper(),
            source=_required_text(payload, "source"),
            is_adjusted=payload["is_adjusted"],
            data_status=status,
        )


@dataclass(frozen=True)
class PortfolioPosition:
    portfolio_id: str
    instrument_id: str
    quantity: str
    cost_basis: str
    currency: str
    valuation_time: str
    source: str

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "PortfolioPosition":
        quantity = Decimal(_decimal(payload.get("quantity"), "quantity"))
        if quantity <= 0:
            raise ContractError("quantity must be greater than zero")
        return cls(
            portfolio_id=_required_text(payload, "portfolio_id"),
            instrument_id=_required_text(payload, "instrument_id"),
            quantity=str(quantity),
            cost_basis=_decimal(payload.get("cost_basis"), "cost_basis"),
            currency=_required_text(payload, "currency").upper(),
            valuation_time=_iso_datetime(payload.get("valuation_time"), "valuation_time"),
            source=_required_text(payload, "source"),
        )


@dataclass(frozen=True)
class PortfolioValuation:
    portfolio_id: str
    valuation_time: str
    nav: str
    cash: str
    currency: str
    source: str
    reconciliation_status: str = "unverified"

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "PortfolioValuation":
        status = payload.get("reconciliation_status", "unverified")
        if status not in {"unverified", "matched", "exception", "not_applicable"}:
            raise ContractError("reconciliation_status is not supported")
        return cls(
            portfolio_id=_required_text(payload, "portfolio_id"),
            valuation_time=_iso_datetime(payload.get("valuation_time"), "valuation_time"),
            nav=_decimal(payload.get("nav"), "nav", allow_negative=True),
            cash=_decimal(payload.get("cash"), "cash", allow_negative=True),
            currency=_required_text(payload, "currency").upper(),
            source=_required_text(payload, "source"),
            reconciliation_status=status,
        )


@dataclass(frozen=True)
class ResearchSignal:
    signal_id: str
    instrument_id: str
    strategy_id: str
    as_of: str
    direction: str
    score: str
    model_version: str
    evidence: str
    source: str

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ResearchSignal":
        direction = _required_text(payload, "direction").lower()
        if direction not in {"buy", "sell", "hold", "watch", "avoid"}:
            raise ContractError("direction must be buy, sell, hold, watch, or avoid")
        score = Decimal(_decimal(payload.get("score"), "score"))
        if score > 100:
            raise ContractError("score must be between 0 and 100")
        return cls(
            signal_id=_required_text(payload, "signal_id"),
            instrument_id=_required_text(payload, "instrument_id"),
            strategy_id=_required_text(payload, "strategy_id"),
            as_of=_iso_datetime(payload.get("as_of"), "as_of"),
            direction=direction,
            score=format(score.normalize(), "f"),
            model_version=_required_text(payload, "model_version"),
            evidence=_required_text(payload, "evidence"),
            source=_required_text(payload, "source"),
        )


@dataclass(frozen=True)
class FundLedgerEvent:
    event_id: str
    fund_id: str
    event_type: str
    amount: str
    currency: str
    effective_at: str
    source: str
    approval_id: str | None = None
    investor_id: str | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "FundLedgerEvent":
        event_type = _required_text(payload, "event_type").lower()
        allowed = {"subscription", "redemption", "realized_pnl", "unrealized_pnl", "realized_loss", "unrealized_loss", "income", "expense"}
        if event_type not in allowed:
            raise ContractError("event_type is not supported")
        return cls(
            event_id=_required_text(payload, "event_id"),
            fund_id=_required_text(payload, "fund_id"),
            event_type=event_type,
            amount=_decimal(payload.get("amount"), "amount"),
            currency=_required_text(payload, "currency").upper(),
            effective_at=_iso_datetime(payload.get("effective_at"), "effective_at"),
            source=_required_text(payload, "source"),
            approval_id=(str(payload["approval_id"]).strip() if payload.get("approval_id") else None),
            investor_id=(str(payload["investor_id"]).strip() if payload.get("investor_id") else None),
        )


def to_payload(record: Any) -> dict[str, Any]:
    """Convert a validated contract dataclass to a JSON-compatible dictionary."""
    if not hasattr(record, "__dataclass_fields__"):
        raise ContractError("record must be a validated contract dataclass")
    return asdict(record)
