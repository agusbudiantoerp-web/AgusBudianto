# Integrated Investment Platform — Foundation

A new, isolated Streamlit hub for the five existing investment applications.

## Safety guarantee

This project is intentionally additive. It does **not** edit, import, overwrite, or write to the databases of:
- AI Equity Research
- TSFA Master V1.5
- Quant Terminal
- IDX Terminal
- PE/VC Investment Analysis

The first release provides a unified navigation shell, an integration manifest, canonical data-contract proposals, and an institutional development roadmap. It does not claim that the five applications already exchange data.

## Run locally

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

## Deploy as a separate Streamlit app

Create a **new** Streamlit Community Cloud app using:
- Repository: `agusbudiantoerp-web/AgusBudianto`
- Branch: `feature/investment-integration-hub-foundation`
- Main file path: `investment-integration/app.py`

This is a separate deployment. Do not change the deployment settings of the five existing apps.

## Modules linked

1. AI Equity Research — https://ai-equity-research-terbaru.streamlit.app/
2. TSFA Master V1.5 — https://tsfa-master-v15.streamlit.app/
3. Quant Terminal — https://agusbudiantoerp-web.github.io/AgusBudianto/projects/quant-terminal/index.html
4. IDX Terminal — https://agusbudiantoerp-web.github.io/AgusBudianto/Projects/idx-terminal/index.html
5. PE/VC Investment Analysis — https://pevc-agusbudianto.streamlit.app/

Source/deployment mappings are documented in `integration_manifest.json`. Some Streamlit deployment branches and entry points remain unverified and must be confirmed before building live adapters.

## Integration principles

- Read-only adapters first; no writes to source systems during initial integration.
- Preserve as-of timestamps, currencies, market, adjustment basis, source and model version.
- Distinguish live, delayed, historical, snapshot and simulated data.
- Establish a canonical instrument, portfolio, position, valuation and event schema.
- Build an append-only auditable fund ledger before enabling accounting workflows.
- Keep order execution disabled until broker connectivity, approvals, limits and reconciliation are independently tested.

## Roadmap

1. Foundation portal (this release)
2. Read-only APIs and source-health monitoring
3. Unified portfolio, risk and NAV reconciliation
4. Fund accounting, investor capital accounts, OMS and settlement
5. Compliance, model validation, disaster recovery and independent audit

This is not a regulated fund operating system and must not be used to accept investor funds or execute trades.
