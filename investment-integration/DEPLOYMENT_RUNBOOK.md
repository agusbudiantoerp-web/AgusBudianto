# Deployment & Operations Runbook

## 1. Deploy a separate Streamlit application

This is a new deployment. Do not repoint, replace, or edit any of the five existing Streamlit/GitHub Pages applications.

In Streamlit Community Cloud:

1. Sign in and choose Create app.
2. Select repository: agusbudiantoerp-web/AgusBudianto.
3. Select branch: feature/investment-integration-hub-foundation.
4. Set main file path: investment-integration/app.py.
5. Give the app a new, distinct subdomain/name such as integrated-investment-platform.
6. Deploy and wait for startup to complete.

The hub URL is not known until Streamlit creates the deployment. Do not publish a guessed URL.

## 2. Configure Streamlit secrets

Open the new app's Settings → Secrets. Add only endpoint URLs and bearer tokens issued for corresponding source APIs. Never commit secrets to GitHub, paste tokens into chat, or put credentials in URL strings.

Example structure (replace placeholders only after a source API is actually deployed):

```toml
IIP_AI_EQUITY_API_URL = "https://<approved-ai-equity-api-host>"
IIP_AI_EQUITY_API_TOKEN = "<secret-issued-for-this-api>"
IIP_TSFA_API_URL = "https://<approved-tsfa-api-host>"
IIP_TSFA_API_TOKEN = "<secret-issued-for-this-api>"
IIP_QUANT_API_URL = "https://<approved-quant-api-host>"
IIP_QUANT_API_TOKEN = "<secret-issued-for-this-api>"
IIP_IDX_API_URL = "https://<approved-idx-api-host>"
IIP_IDX_API_TOKEN = "<secret-issued-for-this-api>"
IIP_PEVC_API_URL = "https://<approved-pevc-api-host>"
IIP_PEVC_API_TOKEN = "<secret-issued-for-this-api>"
```

Leave an entry unset until that source has a real, authenticated, reachable API. Do not use a browser frontend URL as an API URL. Streamlit Cloud cannot reach a service bound to 127.0.0.1 on the user's PC.

## 3. Required source API contract

Each source adapter must provide:
- GET /health returning JSON such as {"status":"ok"}; the hub sends the configured bearer token to this route and blocks redirects.
- Health responses must use application/json and remain under 16 KB.
- GET /v1/<allowlisted-resource> returning the envelope below.
- HTTPS with a valid certificate.
- Bearer-token authentication, least privilege and read-only authorization.
- Timezone-aware as_of, source identity, and truthful data-status classification.
- A maximum response body of 2 MB for the current hub client.

```json
{
  "schema_version": "1.0",
  "data": [],
  "meta": {
    "source": "source-system-id",
    "as_of": "2026-11-30T09:00:00Z",
    "data_status": "historical"
  }
}
```

Supported data status values: live, delayed, historical, snapshot, simulated. Never label simulated or stale data as live.

The hub's read-only resource allowlist is:
- instruments
- market-bars
- research/signals
- portfolios
- portfolios/{portfolio_id}/positions
- portfolios/{portfolio_id}/valuations
- quant/strategies
- idx/issuers
- pevc/deals

The hub does not implement POST, PUT, PATCH, DELETE, order placement, fund transfers, or broker execution.

## 4. First-deployment smoke test

After deployment:
1. Open the new hub URL and verify Executive Overview loads.
2. Open Module Directory and verify all five external links are correct.
3. Open Adapter Health. With no source API secrets configured, all five should safely report Not configured.
4. Open Portfolio & Risk Lab and test with the supplied CSV templates.
5. Open NAV Reconciliation and test only with synthetic/non-client data.
6. Confirm no secrets appear in the UI, logs, or downloadable reports.
7. Confirm the existing five application URLs still open independently.

## 5. Source-by-source integration acceptance

| Source | Minimum required before marking connected |
|---|---|
| AI Equity Research | Authenticated GET API for research signals and canonical instrument IDs; deployed route verified |
| TSFA Master V1.5 | Read-only portfolio/valuation export with valuation timestamp, currency and price provenance |
| Quant Terminal | Read-only strategy/backtest results with CSV-vs-simulated provenance; no public exposure of loopback server |
| IDX Terminal | Read-only issuer/market snapshot with as-of timestamp and source provenance |
| PE/VC Engine | Read-only deals/valuation export with model version, valuation date, currency and audit metadata |

A source is connected only after its health check succeeds and a representative data response passes schema and provenance validation. A green health check alone does not establish data quality or live market connectivity.

## 6. Production gates

Before any institutional/fund operation: shared identity and role authorization, tenant/fund isolation, managed persistent storage, key rotation, audit retention, independent NAV and custody/bank reconciliation, unit-class and fee/equalization rules, validated FX, investor onboarding/KYC/AML, legal and regulatory review, penetration testing, backups, disaster recovery and operational monitoring.

The current NAV/unitization calculations are analytical illustrations only. They are not official fund accounting, investor statements, custody records, or instructions to move money.

## Safety boundary

This runbook deploys only the new hub. It does not authorize edits to the five source applications, changes to main, Production changes, or merging PR #1.
