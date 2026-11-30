from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlparse


SOURCE_ENV = {
    "ai_equity_research": "IIP_AI_EQUITY_API_URL",
    "tsfa_master_v15": "IIP_TSFA_API_URL",
    "quant_terminal": "IIP_QUANT_API_URL",
    "idx_terminal": "IIP_IDX_API_URL",
    "pevc_engine": "IIP_PEVC_API_URL",
}


@dataclass(frozen=True)
class AdapterStatus:
    source_id: str
    configured: bool
    status: str
    endpoint: str | None
    latency_ms: int | None
    detail: str


def _configured_endpoint(source_id: str) -> str | None:
    env_name = SOURCE_ENV.get(source_id)
    if not env_name:
        raise ValueError(f"Unknown source id: {source_id}")
    value = os.environ.get(env_name, "").strip()
    if not value:
        return None
    parsed = urlparse(value)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
    ):
        raise ValueError(f"{env_name} must use HTTPS (HTTP is allowed only for localhost)")
    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError(f"{env_name} must be a valid URL without embedded credentials")
    return value.rstrip("/")


def check_source_health(source_id: str, timeout_seconds: float = 3.0) -> AdapterStatus:
    """Probe only GET /health. No credentials, writes, or application data are sent."""
    try:
        endpoint = _configured_endpoint(source_id)
    except ValueError as exc:
        return AdapterStatus(source_id, True, "invalid_config", None, None, str(exc))
    if not endpoint:
        return AdapterStatus(source_id, False, "not_configured", None, None,
                             "Read-only API endpoint has not been configured.")
    url = endpoint + "/health"
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "IIP-read-only-health-check/0.1"},
        method="GET",
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            latency = int((time.monotonic() - started) * 1000)
            if response.status != 200:
                return AdapterStatus(source_id, True, "unhealthy", endpoint, latency,
                                     f"Health endpoint returned HTTP {response.status}.")
            raw = response.read(16_384)
            try:
                payload: Any = json.loads(raw.decode("utf-8")) if raw else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                return AdapterStatus(source_id, True, "invalid_response", endpoint, latency,
                                     "Health endpoint did not return valid JSON.")
            if isinstance(payload, dict) and payload.get("status") in {"ok", "healthy"}:
                return AdapterStatus(source_id, True, "healthy", endpoint, latency,
                                     "Read-only health check passed.")
            return AdapterStatus(source_id, True, "unknown", endpoint, latency,
                                 "HTTP 200 received; response did not declare status=ok/healthy.")
    except urllib.error.HTTPError as exc:
        latency = int((time.monotonic() - started) * 1000)
        return AdapterStatus(source_id, True, "unhealthy", endpoint, latency,
                             f"Health endpoint returned HTTP {exc.code}.")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        latency = int((time.monotonic() - started) * 1000)
        return AdapterStatus(source_id, True, "unreachable", endpoint, latency,
                             f"Health endpoint could not be reached: {type(exc).__name__}.")


def check_all_sources() -> list[dict[str, Any]]:
    return [asdict(check_source_health(source_id)) for source_id in SOURCE_ENV]
