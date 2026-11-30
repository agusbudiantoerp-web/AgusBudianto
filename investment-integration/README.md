# Integrated Investment Platform

An isolated Streamlit hub for five existing investment applications, with canonical data contracts, read-only adapter health checks and automated CI validation.

## Safety boundary

This repository path is additive. The hub does **not** edit, import, overwrite or write to the five source applications or their databases. It does not scrape private Streamlit interfaces, accept investor money, or execute broker orders.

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

Do not change the deployment settings of the five existing apps.

## Five source modules

The URLs, source repositories, paths, data boundaries and next adapter targets are maintained in `integration_manifest.json`.

1. AI Equity Research — https://ai-equity-research-terbaru.streamlit.app/
2. TSFA Master V1.5 — https://tsfa-master-v15.streamlit.app/
3. Quant Terminal — https://agusbudiantoerp-web.github.io/AgusBudianto/projects/quant-terminal/index.html
4. IDX Terminal — https://agusbudiantoerp-web.github.io/AgusBudianto/Projects/idx-terminal/index.html
5. PE/VC Investment Analysis — https://pevc-agusbudianto.streamlit.app/

Some Streamlit deployment branches and entry points remain unverified. No live data exchange is claimed until each source exposes a documented API.

## Read-only adapter health

The Adapter Health page probes only `GET /health` for configured sources. Configure the corresponding environment variables or Streamlit secrets:

- `IIP_AI_EQUITY_API_URL`
- `IIP_TSFA_API_URL`
- `IIP_QUANT_API_URL`
- `IIP_IDX_API_URL`
- `IIP_PEVC_API_URL`

Each value must be an HTTPS base URL (HTTP is allowed only for localhost development). The endpoint must return JSON with `{"status":"ok"}` or `{"status":"healthy"}`. Do not configure these until the source provides an authenticated, read-only API. The current source deployments have not yet been verified to expose these endpoints, so the default state is **Not configured**.

## Data contracts and controls

Validated contracts are in `core/contracts.py`:
- Instrument
- MarketBar, including timezone-aware timestamp and data provenance
- ResearchSignal, including model version and score bounds
- PortfolioValuation, including explicit reconciliation status

Adapter probes are in `core/adapters.py`. They perform no writes and send no application credentials.

## Automated checks

GitHub Actions validates manifest JSON, compiles the Python modules and runs contract tests on pushes and pull requests that touch `investment-integration/**`.

## Institutional roadmap

1. Read-only APIs and source-health monitoring
2. Unified portfolio, risk and NAV reconciliation
3. Fund accounting, investor capital accounts, OMS and settlement
4. Compliance, model validation, disaster recovery and independent audit

This foundation is not a regulated fund operating system, fund administrator, broker OMS, custodian or investor portal.
