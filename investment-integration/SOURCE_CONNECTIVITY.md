# Source Connectivity Audit

This audit records what is present in the source repositories. It distinguishes code-level interfaces from publicly reachable deployed APIs. A local development server is not a cloud API.

| Source | Verified source-side interface | Deployment connectivity | Integration action |
|---|---|---|---|
| AI Equity Research | Optional FastAPI router in `Projects/ai-equity-research-v2/daily_signal_api.py`; GET `/api/daily-signal/latest`; router must be mounted by its host application. POST `/scan` is deliberately excluded from this read-only hub. | The deployed Streamlit URL has not been verified to expose this router. | Confirm router mounting and expose an authenticated read-only v1 endpoint/envelope. |
| TSFA Master V1.5 | `time-series/TSFA_MASTER_APP.py` selects and executes version source files in-process; V1.5 source is under `V1_5_TEMP_BACKUP/TSFA_Dual_Market_V1_5.py`. | No read-only HTTP API was identified in the inspected master wrapper. | Add a separate read-only export/API module in a future source-repository PR after confirming the deployed V1.5 code path. |
| Quant Terminal | `projects/quant-terminal/server.py` has local GET routes including `/api/data`, `/api/universe`, `/api/walkforward`, `/api/portfolio`, `/api/pwf`, `/api/montecarlo`, `/api/stress`, `/api/mwf`, `/api/compare`, and `/api/exps`. | Local server binds to `127.0.0.1` (default port 8000); it is not the GitHub Pages deployment. If CSV data is absent, its backend can fall back to simulated data. | Use only local GET routes in a local deployment adapter; always retain the returned source label and distinguish simulation from CSV. Do not expose its local server publicly without a separate security review. |
| IDX Terminal | `Projects/idx-terminal/idx_server.py` has local GET routes `/api/snapshot`, `/api/detail`, `/api/news`, `/api/holders`, and `/api/broker`. | Local server binds to loopback and selects an available local port; GitHub Pages itself does not host this Python server. | Add local GET adapter and normalize snapshot/detail provenance. Do not call its POST `/api/upload` from this hub. |
| PE/VC Engine | `pevc-terminal/app.py` includes downloadable audit-trail and due-diligence CSV outputs; calculation functions live in `pevc-terminal/pevc_engine/engine.py`. | No read-only API route was identified in the inspected Streamlit app. | Add a versioned export envelope or a separate read-only API in a future source-repository PR. |

## Deployment conclusion

The current integrated Streamlit hub can open all five deployments, calculate portfolio/risk/NAV metrics from operator-supplied files, and query source systems that implement the versioned read-only API contract. It cannot securely reach Python servers bound to a user's `127.0.0.1` from Streamlit Community Cloud. That requires either running the hub locally on the same machine or deploying separately secured source APIs to reachable HTTPS endpoints.

## Data integrity requirements

1. Source adapters must never silently promote simulated values to live or historical market data.
2. Every response must include source ID, timezone-aware `as_of`, currency where relevant, schema version and data-status classification.
3. Use read-only routes only; source write routes and trade/order actions are out of scope.
4. Keep each source application's existing deployment and data store independent until an explicit migration and reconciliation plan is approved.
5. Do not infer exact deployed code versions from a GitHub default branch; verify the Streamlit deployment's repository, branch and entrypoint separately.


## Import boundary

The integration hub provides a session-only Source Data Import Center for CSV exports and versioned JSON envelopes. CSV provenance is explicitly operator-declared; it is not independently authenticated by the hub. Canonical import is restricted to instruments, market bars, research signals, portfolio positions and portfolio valuations. Each upload is size/row bounded, validated against the canonical contract, and checked for duplicate record keys. No write is made to any source application or persistent database. Source-specific proprietary columns require an explicitly reviewed mapping before they can be normalized.


## Legacy adapter availability (v0.24)

The hub includes an optional raw-diagnostic adapter for the source-side GET routes verified above:
- AI Equity Research: `/api/daily-signal/latest`
- Quant Terminal: `/api/data`, `/api/universe`, `/api/walkforward`, `/api/portfolio`, `/api/pwf`, `/api/montecarlo`, `/api/stress`, `/api/mwf`, `/api/compare`, `/api/exps`
- IDX Terminal: `/api/snapshot`, `/api/detail`, `/api/news`, `/api/holders`, `/api/broker`

This adapter is intentionally a diagnostic bridge, not a canonical integration. It enforces an exact route allowlist, GET-only requests, HTTPS for remote endpoints (HTTP only for localhost), optional bearer authentication, redirect blocking, JSON content-type validation, a 30-second maximum timeout and a 2 MB response cap. It does not map proprietary fields, infer timestamps/currencies, mark records live, or load results into dashboard datasets. TSFA and PE/VC remain import-only until a verified source API/export contract exists.

A loopback endpoint can be reached only when the hub runs on the same machine/network context as that source server. A Streamlit Community Cloud deployment cannot reach the user's desktop `127.0.0.1`.
