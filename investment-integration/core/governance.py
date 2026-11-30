from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


class GovernanceError(ValueError):
    """Raised when portfolio governance inputs are invalid."""


def evaluate_data_governance(
    snapshot: dict[str, Any],
    *,
    risk_limits: dict[str, Any] | None = None,
    now: datetime | None = None,
    max_mark_age_days: int = 3,
    allow_simulated_marks: bool = False,
) -> dict[str, Any]:
    """Assess analytical readiness from mark provenance and configured risk-limit results.

    ANALYTICS_READY is not an investment approval, trade authorization, or compliance sign-off.
    """
    if max_mark_age_days < 0:
        raise GovernanceError("max_mark_age_days cannot be negative")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise GovernanceError("now must include a timezone")
    cutoff = current - timedelta(days=max_mark_age_days)
    findings: list[dict[str, str]] = []
    seen: set[str] = set()

    for holding in snapshot.get("holdings", []):
        ticker = str(holding.get("ticker", "UNKNOWN"))
        status = str(holding.get("data_status", "")).strip().lower()
        as_of = str(holding.get("price_as_of", "")).strip()
        source = str(holding.get("price_source", "")).strip()
        if not status or not as_of or not source:
            code, severity, detail = (
                "MISSING_PROVENANCE", "BLOCK",
                f"{ticker}: price status, timestamp and source are all required.",
            )
        else:
            if status not in {"live", "delayed", "historical", "snapshot", "simulated"}:
                code, severity, detail = (
                    "UNKNOWN_DATA_STATUS", "BLOCK",
                    f"{ticker}: unsupported data status '{status}'; use live, delayed, historical, snapshot or simulated.",
                )
            else:
                code = severity = detail = ""
            try:
                marked_at = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
                if marked_at.tzinfo is None:
                    raise ValueError("timezone missing")
            except ValueError:
                code, severity, detail = (
                    "INVALID_TIMESTAMP", "BLOCK",
                    f"{ticker}: price timestamp is not timezone-aware ISO-8601.",
                )
            else:
                if code:
                    pass
                elif status == "simulated" and not allow_simulated_marks:
                    code, severity, detail = (
                        "SIMULATED_MARK", "BLOCK",
                        f"{ticker}: simulated marks are prohibited for analytical readiness.",
                    )
                elif marked_at > current:
                    code, severity, detail = (
                        "FUTURE_MARK", "BLOCK",
                        f"{ticker}: price timestamp is later than the assessment time.",
                    )
                elif marked_at < cutoff:
                    code, severity, detail = (
                        "STALE_MARK", "REVIEW",
                        f"{ticker}: price mark is older than {max_mark_age_days} day(s).",
                    )
                elif status in {"historical", "delayed"}:
                    code, severity, detail = (
                        "NON_LIVE_MARK", "REVIEW",
                        f"{ticker}: {status} price provenance requires operator review.",
                    )
                else:
                    continue
        if code not in seen:
            findings.append({"code": code, "severity": severity, "detail": detail})
            seen.add(code)

    limits = risk_limits or {}
    breaches = int(limits.get("breach_count", 0) or 0)
    if breaches:
        findings.append({
            "code": "RISK_LIMIT_BREACH",
            "severity": "BLOCK",
            "detail": f"{breaches} configured portfolio risk limit breach(es) require resolution.",
        })

    severities = {item["severity"] for item in findings}
    status = "BLOCKED" if "BLOCK" in severities else (
        "REVIEW_REQUIRED" if findings else "ANALYTICS_READY"
    )
    return {
        "status": status,
        "finding_count": len(findings),
        "block_count": sum(item["severity"] == "BLOCK" for item in findings),
        "review_count": sum(item["severity"] == "REVIEW" for item in findings),
        "findings": findings,
        "assessment_as_of": current.isoformat(),
        "max_mark_age_days": max_mark_age_days,
        "allow_simulated_marks": allow_simulated_marks,
        "decision_boundary": (
            "Analytical readiness only. Not investment approval, trade authorization, "
            "regulatory compliance certification, or independent valuation assurance."
        ),
    }
