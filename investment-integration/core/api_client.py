from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any
from urllib.parse import urlparse


API_BASE_ENV = {
    "ai_equity_research": "IIP_AI_EQUITY_API_URL",
    "tsfa_master_v15": "IIP_TSFA_API_URL",
    "quant_terminal": "IIP_QUANT_API_URL",
    "idx_terminal": "IIP_IDX_API_URL",
    "pevc_engine": "IIP_PEVC_API_URL",
}
API_TOKEN_ENV = {key: value.replace("_API_URL", "_API_TOKEN") for key, value in API_BASE_ENV.items()}
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class ReadOnlyAPIError(RuntimeError):
    """A source API is unavailable or violates the integration contract."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ReadOnlyAPIError("Source API redirects are blocked for credential safety.")


def _base_url(source_id: str) -> str:
    env_name = API_BASE_ENV.get(source_id)
    if not env_name:
        raise ReadOnlyAPIError("Unknown source application.")
    value = os.environ.get(env_name, "").strip()
    if not value:
        raise ReadOnlyAPIError(f"{env_name} is not configured.")
    parsed = urlparse(value)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
    ):
        raise ReadOnlyAPIError(f"{env_name} must use HTTPS.")
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ReadOnlyAPIError(f"{env_name} must be a clean base URL without credentials or query strings.")
    return value.rstrip("/")


def _resource_path(resource: str, path_params: dict[str, str] | None = None) -> str:
    allowed = {
        "instruments", "market-bars", "research/signals", "portfolios",
        "quant/strategies", "idx/issuers", "pevc/deals",
    }
    if resource in allowed:
        return resource
    params = path_params or {}
    if resource in {"portfolios/positions", "portfolios/valuations"}:
        portfolio_id = str(params.get("portfolio_id", "")).strip()
        if not portfolio_id or len(portfolio_id) > 128:
            raise ReadOnlyAPIError("A valid portfolio_id path parameter is required.")
        safe_id = urllib.parse.quote(portfolio_id, safe="")
        suffix = "positions" if resource.endswith("positions") else "valuations"
        return f"portfolios/{safe_id}/{suffix}"
    raise ReadOnlyAPIError("Resource is not in the read-only API allowlist.")


def validate_response_envelope(payload: Any, expected_source_id: str) -> dict[str, Any]:
    """Validate the canonical read-only envelope and bind it to the requested source."""
    if expected_source_id not in API_BASE_ENV:
        raise ReadOnlyAPIError("Unknown source application.")
    if not isinstance(payload, dict):
        raise ReadOnlyAPIError("Source response must be a JSON object.")
    if payload.get("schema_version") != "1.0":
        raise ReadOnlyAPIError("Source response schema_version must be '1.0'.")
    if not isinstance(payload.get("data"), (dict, list)) or not isinstance(payload.get("meta"), dict):
        raise ReadOnlyAPIError("Source response must contain data and meta objects.")
    data = payload["data"]
    if isinstance(data, list) and any(not isinstance(item, dict) for item in data):
        raise ReadOnlyAPIError("Every item in a source data array must be a JSON object.")
    meta = payload["meta"]
    required_meta = {"source", "as_of", "data_status"}
    if not required_meta.issubset(meta):
        raise ReadOnlyAPIError("Source response meta must include source, as_of and data_status.")
    source = meta["source"]
    if not isinstance(source, str) or source.strip() != expected_source_id:
        raise ReadOnlyAPIError("Source response meta.source does not match the requested source.")
    if not isinstance(meta["as_of"], str):
        raise ReadOnlyAPIError("Source response meta.as_of must be an ISO-8601 datetime.")
    try:
        as_of = datetime.fromisoformat(meta["as_of"].replace("Z", "+00:00"))
    except ValueError as exc:
        raise ReadOnlyAPIError("Source response meta.as_of must be an ISO-8601 datetime.") from exc
    if as_of.tzinfo is None:
        raise ReadOnlyAPIError("Source response meta.as_of must include a timezone.")
    if meta["data_status"] not in {"live", "delayed", "historical", "snapshot", "simulated"}:
        raise ReadOnlyAPIError("Source response has an unsupported data_status.")
    return payload


def read_only_get(
    source_id: str,
    resource: str,
    *,
    query: dict[str, str | int] | None = None,
    path_params: dict[str, str] | None = None,
    timeout_seconds: float = 8.0,
) -> dict[str, Any]:
    """GET a versioned, allowlisted source resource. No write verbs are implemented."""
    if not isinstance(timeout_seconds, (int, float)) or not 0 < timeout_seconds <= 60:
        raise ReadOnlyAPIError("timeout_seconds must be greater than 0 and no more than 60 seconds.")
    base = _base_url(source_id)
    path = _resource_path(resource, path_params)
    query_string = urllib.parse.urlencode(query or {})
    url = f"{base}/v1/{path}" + (f"?{query_string}" if query_string else "")
    headers = {"Accept": "application/json", "User-Agent": "IIP-read-only-adapter/0.3"}
    token_name = API_TOKEN_ENV[source_id]
    token = os.environ.get(token_name, "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout_seconds) as response:
            if response.status != 200:
                raise ReadOnlyAPIError(f"Source returned HTTP {response.status}.")
            content_type = response.headers.get("Content-Type", "")
            if "application/json" not in content_type.lower():
                raise ReadOnlyAPIError("Source response Content-Type must be application/json.")
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except ReadOnlyAPIError:
        raise
    except urllib.error.HTTPError as exc:
        raise ReadOnlyAPIError(f"Source returned HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ReadOnlyAPIError(f"Source API could not be reached ({type(exc).__name__}).") from exc
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ReadOnlyAPIError("Source response exceeds the 2 MB safety limit.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReadOnlyAPIError("Source response is not valid UTF-8 JSON.") from exc
    return validate_response_envelope(payload, source_id)
