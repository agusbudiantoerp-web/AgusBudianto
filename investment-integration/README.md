# Integrated Investment Platform

An isolated Streamlit workspace that brings five existing investment applications into one navigation layer and adds portfolio analytics, illustrative event-priced unitized NAV, historical risk metrics (Sharpe, Sortino, Calmar, downside deviation, drawdown, VaR/CVaR), a period NAV bridge, illustrative unitized NAV event pricing, canonical data contracts, a versioned read-only API client/console, authenticated, redirect-blocked and response-bounded adapter health checks, portfolio data-governance gates, exportable governance reports and automated CI.

## Isolation and safety

All changes are additive under `investment-integration/` plus one repository-level GitHub Actions workflow. The five source applications and their databases are not edited. This hub does not scrape private Streamlit interfaces, send broker orders, accept investor funds, or represent an official fund administrator.

The portfolio and NAV pages calculate only from files explicitly uploaded by the operator. No source app is assumed to expose an API. The NAV bridge is marked **CALCULATED · UNVERIFIED** until reconciled to independent administrator, bank and custodian records and approved under formal controls.

## Run locally

```bash
cd investment-integration
python -m pip install -r requirements.txt
streamlit run app.py
```

## Deploy as a separate Streamlit app

Create a **new** Streamlit Community Cloud app:
- Repository: `agusbudiantoerp-web/AgusBudianto`
- Branch: `feature/investment-integration-hub-foundation`
- Main file path: `investment-integration/app.py`

Do not change the deployment settings of the five existing apps. Streamlit Community Cloud deployment still requires an operator to create the new app; this repository change does not publish a live URL automatically.

## Five source modules

The URLs, source repositories, paths, data boundaries and adapter targets are maintained in `integration_manifest.json`.

1. AI Equity Research — https://ai-equity-research-terbaru.streamlit.app/
2. TSFA Master V1.5 — https://tsfa-master-v15.streamlit.app/
3. Quant Terminal — https://agusbudiantoerp-web.github.io/AgusBudianto/projects/quant-terminal/index.html
4. IDX Terminal — https://agusbudiantoerp-web.github.io/AgusBudianto/Projects/idx-terminal/index.html
5. PE/VC Investment Analysis — https://pevc-agusbudianto.streamlit.app/

Some Streamlit deployment branches and entry points remain unverified. No live data exchange is claimed until each source exposes a documented API.

## Portfolio & Risk Lab

Upload:
- Holdings: `portfolio_id,instrument_id,ticker,quantity,cost_basis,currency,sector`
- Price marks: `instrument_id,price,currency,as_of,source,data_status`
- Daily returns: `date,daily_return`

Templates are provided under `templates/` and are downloadable in the app. Daily return is a decimal (0.01 = +1%). The workspace calculates position market value, cost, unrealized P&L, portfolio weights, sector concentration, annualized return/volatility, Sharpe ratio, maximum drawdown, historical VaR and CVaR.

No FX conversion is implied. Mixed-currency portfolios are rejected until a separately validated FX source and conversion policy exist. Price marks must carry timezone-aware timestamps, currency, source and provenance status.


## Portfolio data governance gate (v0.11.0)

The Portfolio & Risk Lab now evaluates analytical readiness using mark provenance and configured risk limits:
- Blocks simulated marks by default, missing provenance, invalid/non-timezoned timestamps, future marks and configured risk-limit breaches.
- Flags stale marks (default maximum age: three days) and delayed/historical marks for operator review.
- Produces an exportable JSON governance report containing the portfolio snapshot, risk-limit result and data-governance findings.

Statuses are **BLOCKED**, **REVIEW_REQUIRED** and **ANALYTICS_READY**. The last status means only that the configured analytical data checks passed; it is not an investment approval, order authorization, compliance certification or independent valuation assurance.

## NAV Reconciliation

The period bridge supports subscriptions, redemptions, realized/unrealized P&L, realized/unrealized losses, income and expenses. It rejects mixed-currency event batches until a separately validated FX conversion policy is implemented. An additional illustrative unitization ledger issues/cancels units at each event-time NAV per unit and reports closing units, closing NAV per unit and unit-price return. All event amounts are positive magnitudes; event type determines direction. Event IDs must be unique and each event must include currency, source and a timezone-aware effective timestamp. All events must use the selected reporting currency; no FX conversion is performed.

The unitization is a simplified analytical illustration, not official unitized NAV, investor capital accounting, fee equalization, swing pricing, multi-class accounting, official NAV production or independent reconciliation. Outputs are intentionally labeled unverified.

## Versioned read-only source API\n\nThe Read-only Data API Console can query only allowlisted GET resources: instruments, market bars, research signals, portfolios, portfolio positions/valuations, quantitative strategies, IDX issuers and PE/VC deals. The API client enforces HTTPS for remote hosts, blocks redirects, limits responses to 2 MB, optionally sends a bearer token, validates schema version and provenance metadata, and has no write methods.\n\nConfigure endpoint and token pairs in Streamlit secrets or environment variables:\n\n- `IIP_AI_EQUITY_API_URL` / `IIP_AI_EQUITY_API_TOKEN`\n- `IIP_TSFA_API_URL` / `IIP_TSFA_API_TOKEN`\n- `IIP_QUANT_API_URL` / `IIP_QUANT_API_TOKEN`\n- `IIP_IDX_API_URL` / `IIP_IDX_API_TOKEN`\n- `IIP_PEVC_API_URL` / `IIP_PEVC_API_TOKEN`\n\nThe OpenAPI 3.1 contract is in `openapi.yaml`. The source-code and deployment reachability audit is in `SOURCE_CONNECTIVITY.md`. The source services must implement the routes and return the versioned response envelope before the console can retrieve live records. The current Streamlit and GitHub Pages deployments have not been confirmed to expose these APIs.\n\n## Read-only adapter health

The Adapter Health page probes only `GET /health` for configured sources. Configure the corresponding environment variables or Streamlit secrets:

- `IIP_AI_EQUITY_API_URL`
- `IIP_TSFA_API_URL`
- `IIP_QUANT_API_URL`
- `IIP_IDX_API_URL`
- `IIP_PEVC_API_URL`

Each value must be an HTTPS base URL (HTTP is allowed only for localhost development). The endpoint must return JSON with `{"status":"ok"}` or `{"status":"healthy"}`. Do not configure these until the source provides an authenticated, read-only API. Default state is **Not configured**.

## Canonical contracts

Validated types in `core/contracts.py`:
- Instrument
- MarketBar (timezone-aware, provenance-aware and OHLC-consistent)
- PortfolioPosition
- PortfolioValuation (explicit reconciliation status)
- ResearchSignal (model version and bounded score)
- FundLedgerEvent (event ID, source, approval and investor references)

Analytics live in `core/analytics.py`; read-only probes live in `core/adapters.py`.

## Automated checks

GitHub Actions validates manifest JSON, compiles the Python modules and runs unit tests on pushes to the integration branch and pull requests targeting `main`.

## Institutional roadmap

1. Authenticated read-only APIs and source-health monitoring
2. Persistent PostgreSQL data platform, FX controls and unified portfolio exposures
3. Independently reconciled NAV, unitized investor capital accounts and fund accounting
4. OMS, broker connectivity, allocations and settlement reconciliation
5. Compliance, model validation, disaster recovery, penetration testing and independent audit

This foundation is not a regulated fund operating system, fund administrator, broker OMS, custodian or investor portal. Production institutional readiness requires qualified legal, compliance, risk, operations and independent assurance review.


## Market data provenance gate (v0.13.0)

The portfolio readiness gate accepts only the explicit data-status values `live`, `delayed`, `historical`, `snapshot`, and `simulated`. Unknown or misspelled statuses are blocked rather than being treated as fresh, trusted marks. A recognized status still requires a timezone-aware timestamp and a named source; delayed/historical and stale marks require review, while simulated marks block analytical readiness by default.


## Analytical input and API timeout controls (v0.14.0)

Historical risk calculations reject non-finite annual risk-free rates and rates at or below -100%. Read-only source API calls enforce a finite request timeout greater than zero and no longer than 60 seconds, preventing unbounded waits from configuration or caller input.


## Portfolio governance validation (v0.15.0)

The analytical readiness gate validates the snapshot and holdings structure, requires a non-negative integer mark-age policy, and rejects malformed, negative, fractional or boolean risk-breach counts. Findings are retained per ticker rather than collapsed solely by finding code, so a portfolio report shows each affected holding. These controls validate inputs; they do not certify investment suitability or regulatory compliance.


## Multi-fund exposure workspace (v0.16.0)

The Multi-Fund Exposure Lab consolidates positions by independent fund ID, retains fund-level valuation and holdings, and reports issuer and sector exposure inside separate currency buckets. It intentionally does not add IDR and USD together, perform implicit FX conversion, or represent the output as official fund NAV/accounting. Input marks retain the existing timestamp, source, currency and data-status validation contract. Export is available as a JSON analytical report marked calculated_unverified.


## Fund-specific mandate monitoring (v0.17.0)

The Multi-Fund Exposure Lab can evaluate uploaded limits independently for each fund. CSV columns are `fund_id,limit_type,limit_key,max_weight_pct`; supported limit types are `issuer`, `sector`, and `currency`. The engine validates fund references, duplicate limits and finite 0–100% thresholds, then reports PASS/BREACH with actual weights and excess. Limits are not netted across funds, and currency exposures remain subject to the existing single-currency-per-fund boundary. This is configurable concentration monitoring, not a regulatory or legal compliance certification.


## Source identity and envelope validation (v0.18.0)

The read-only API client now binds each response envelope to the source application selected for the request. `meta.source` must exactly match the stable source ID (for example `idx_terminal`), preventing one configured endpoint from silently presenting itself as another source. The validator also requires schema version `1.0`, an object or object-array data payload, timezone-aware ISO-8601 `meta.as_of`, and an allowlisted provenance status. Scalar entries in data arrays, unknown source IDs, mismatched source identities and invalid timestamps are rejected before the payload is returned to the UI. This is contract validation, not proof that the underlying financial data is independently correct.


## Canonical source normalization (v0.19.0)

Validated read-only envelopes can now be normalized into strict canonical records for instruments, market bars, research signals, portfolio positions and portfolio valuations. The normalizer binds each record to the selected source ID, inherits market-bar provenance from the envelope, rejects record/envelope source or status conflicts, and validates financial fields through the canonical dataclasses. The Read-only Data API Console presents a canonical table and JSON export for supported resources. Other allowlisted resources remain visible as validated raw envelopes until a canonical model is defined; they are not silently coerced. Normalization validates structure and consistency, not the economic accuracy or completeness of source data.


## Normalization envelope hardening (v0.20.0)

The canonical normalizer independently re-checks the envelope schema version, source identity, timezone-aware `as_of`, and allowed provenance status rather than relying solely on the API client's prior validation. This protects alternate callers and future internal workflows that may invoke normalization directly. Regression tests cover schema drift, unknown status values and timestamps without timezone information.


## Source Data Import Center (v0.21.0)

The isolated hub now accepts operator-supplied CSV exports and versioned JSON envelopes for five canonical resources: instruments, market bars, research signals, portfolio positions and portfolio valuations. CSV imports require an explicit timezone-aware as-of timestamp and an allowed provenance classification. JSON imports must identify the selected source exactly and pass the canonical envelope checks. Uploads are limited to 5 MB and 50,000 rows; duplicate canonical record keys are rejected. Imports are processed in session memory and can be exported as canonical JSON. No uploaded records are persisted, no source application is modified, and proprietary source columns are not guessed or silently mapped. CSV templates use the canonical field names shown in the UI.
