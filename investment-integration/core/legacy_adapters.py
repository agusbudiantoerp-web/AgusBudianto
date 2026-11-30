from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse

from core.api_client import API_BASE_ENV, API_TOKEN_ENV, MAX_RESPONSE_BYTES, ReadOnlyAPIError


LEGACY_READ_ROUTES = {
    "ai_equity_research": ("/api/daily-signal/latest",),
    "quant_terminal": (
        "/api/data", "/api/universe", "/api/walkforward", "/api/portfolio",
        "/api/pwf", "/api/montecarlo", "/api/stress", "/api/mwf",
        "/api/compare", "/api/exps",
    ),
    "idx_terminal": ("/api/snapshot", "/api/detail", "/api/news", "/api/holders", "/api/broker"),
}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ReadOnlyAPIError("Legacy source redirects are blocked.")


def read_legacy_get(source_id: str, route: str, *, timeout_seconds: float = 8.0) -> dict[str, Any]:
    """Fetch a verified legacy GET route as raw diagnostic data; never canonicalize it."""
    if source_id not in LEGACY_READ_ROUTES or route not in LEGACY_READ_ROUTES[source_id]:
        raise ReadOnlyAPIError("Legacy route is not in the source-specific GET allowlist.")
    if not isinstance(timeout_seconds, (int, float)) or not 0 < timeout_seconds <= 30:
        raise ReadOnlyAPIError("timeout_seconds must be greater than 0 and no more than 30 seconds.")
    env_name = API_BASE_ENV[source_id]
    base = os.environ.get(env_name, "").strip()
    if not base:
        raise ReadOnlyAPIError(f"{env_name} is not configured.")
    parsed = urlparse(base)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
    ):
        raise ReadOnlyAPIError("Legacy source URL must use HTTPS; HTTP is allowed only for localhost.")
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ReadOnlyAPIError("Legacy source URL must not contain credentials, query or fragment.")
    headers = {"Accept": "application/json", "User-Agent": "IIP-legacy-read-only-diagnostic/0.1"}
    token = os.environ.get(API_TOKEN_ENV[source_id], "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(base.rstrip("/") + route, headers=headers, method="GET")
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout_seconds) as response:
            if response.status != 200:
                raise ReadOnlyAPIError(f"Legacy source returned HTTP {response.status}.")
            content_type = response.headers.get("Content-Type", "")
            if "application/json" not in content_type.lower():
                raise ReadOnlyAPIError("Legacy source response Content-Type must be application/json.")
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except ReadOnlyAPIError:
        raise
    except urllib.error.HTTPError as exc:
        raise ReadOnlyAPIError(f"Legacy source returned HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ReadOnlyAPIError(f"Legacy source could not be reached ({type(exc).__name__}).") from exc
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ReadOnlyAPIError("Legacy source response exceeds the 2 MB safety limit.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReadOnlyAPIError("Legacy source did not return valid UTF-8 JSON.") from exc
    return {
        "source_id": source_id,
        "route": route,
        "integration_mode": "legacy_raw_diagnostic",
        "canonicalized": False,
        "provenance_verified": False,
        "data": payload,
        "limitations": [
            "Legacy payload is raw diagnostic data; no canonical schema or provenance was verified.",
            "Do not treat values as live, historical or investment-ready without source-level validation.",
            "This diagnostic performs GET only and does not write to the source application.",
        ],
    }
