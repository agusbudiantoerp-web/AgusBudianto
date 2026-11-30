from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).parent
MANIFEST = json.loads((ROOT / "integration_manifest.json").read_text(encoding="utf-8"))

st.set_page_config(
    page_title="Integrated Investment Platform",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
.block-container {padding-top: 1.6rem; max-width: 1500px;}
.hero {padding: 1.5rem 1.7rem; border: 1px solid rgba(128,128,128,.28);
       border-radius: 18px; background: linear-gradient(120deg, rgba(26,48,78,.22), rgba(24,110,94,.10));}
.eyebrow {font-size: .76rem; letter-spacing: .14em; font-weight: 700; opacity: .72;}
.module-card {padding: 1rem; border: 1px solid rgba(128,128,128,.28);
              border-radius: 14px; min-height: 190px;}
.small-muted {font-size: .82rem; opacity: .72;}
.pill {display:inline-block; padding:.18rem .55rem; border-radius:999px;
       border:1px solid rgba(128,128,128,.35); font-size:.72rem;}
</style>
""", unsafe_allow_html=True)

modules = MANIFEST["modules"]
module_by_id = {m["id"]: m for m in modules}

with st.sidebar:
    st.markdown("## INVESTMENT PLATFORM")
    st.caption("Integration Hub · Foundation")
    page = st.radio(
        "Workspace",
        ["Executive Overview", "Module Directory", "Integration Blueprint", "Institutional Roadmap"],
        label_visibility="collapsed",
    )
    st.divider()
    st.caption("Safety boundary")
    st.info("This hub is isolated from the five existing applications. It does not write to their databases or modify their deployments.", icon="🔒")

if page == "Executive Overview":
    st.markdown('<div class="hero"><div class="eyebrow">MULTI-ASSET · MULTI-STRATEGY · GOVERNANCE-FIRST</div><h1>Integrated Investment Platform</h1><p>One institutional workspace connecting public-market research, portfolio analytics, quantitative strategies, IDX market intelligence, and private-capital valuation.</p></div>', unsafe_allow_html=True)
    st.write("")
    cols = st.columns(4)
    metrics = [
        ("Connected modules", str(len(modules)), "Five existing applications"),
        ("Shared data layer", "Not connected", "Adapter and data contracts are next"),
        ("Order execution", "Disabled", "No broker orders from this hub"),
        ("Fund accounting", "Not implemented", "Requires controlled NAV ledger"),
    ]
    for col, (label, value, note) in zip(cols, metrics):
        col.metric(label, value)
        col.caption(note)

    st.subheader("Investment workflow")
    stages = [
        ("01 · Discover", "IDX Terminal", "Market breadth, issuer activity, ownership and market context."),
        ("02 · Research", "AI Equity Research", "Fundamentals, valuation, thesis, signals and risk assessment."),
        ("03 · Test", "Quant Terminal", "Strategy research, backtesting and robustness checks."),
        ("04 · Allocate & monitor", "TSFA Master V1.5", "Portfolio analytics, performance and risk monitoring."),
        ("05 · Private capital", "PE/VC Engine", "DCF, comparable valuation, LBO and venture scenarios."),
    ]
    for title, module, detail in stages:
        with st.container(border=True):
            left, right = st.columns([1, 3])
            left.markdown(f"**{title}**")
            left.caption(module)
            right.write(detail)

    st.warning("Integration status: this release is a safe portal shell. The five applications remain separate systems. No shared portfolio, market-data API, authentication federation, or database writes are enabled yet.")
    st.caption("All external modules open in their existing deployment. The hub does not proxy credentials or scrape private application data.")

elif page == "Module Directory":
    st.title("Module Directory")
    st.caption("Existing applications are preserved and linked as independent systems.")
    for start in range(0, len(modules), 2):
        cols = st.columns(2)
        for col, module in zip(cols, modules[start:start + 2]):
            with col:
                with st.container(border=True):
                    st.markdown(f"### {module['name']}")
                    st.caption(module["role"])
                    st.write(module["description"])
                    st.markdown(f'<span class="pill">{module["integration_status"]}</span>', unsafe_allow_html=True)
                    st.write("")
                    st.link_button("Open existing application ↗", module["deployment_url"], use_container_width=True)
                    with st.expander("Source and integration notes"):
                        st.write(f"**Source repository:** {module['source_repository']}")
                        st.write(f"**Source path:** {module['source_path']}")
                        st.write(f"**Data boundary:** {module['data_boundary']}")
                        st.write(f"**Next adapter:** {module['next_adapter']}")

elif page == "Integration Blueprint":
    st.title("Integration Blueprint")
    st.caption("Target architecture. The shared services below are design targets, not deployed services.")
    st.subheader("System topology")
    st.code("""
IDX Terminal ───────┐
Quant Terminal ─────┤
AI Equity Research ─┼──> Integration API / Event Contracts
TSFA Master ────────┤             │
PE/VC Engine ───────┘             v
                         Shared Data Platform
                      (Neon PostgreSQL + object store)
                                  │
                                  v
                      Fund Operations & Governance
               (NAV, OMS, reconciliation, compliance)
""", language="text")

    st.subheader("Canonical contracts")
    contracts = [
        ("Instrument", "instrument_id, ticker, exchange, asset_class, currency, issuer_id"),
        ("MarketBar", "instrument_id, timestamp, open, high, low, close, volume, source, is_adjusted"),
        ("ResearchSignal", "signal_id, instrument_id, strategy_id, as_of, score, direction, evidence, model_version"),
        ("PortfolioPosition", "portfolio_id, instrument_id, quantity, cost_basis, currency, valuation_time"),
        ("PortfolioValuation", "portfolio_id, valuation_time, nav, cash, gross_exposure, net_exposure, source"),
        ("Order & Fill", "order_id, portfolio_id, instrument_id, side, quantity, limit_price, status, broker_ref"),
        ("FundLedgerEvent", "event_id, fund_id, investor_id, event_type, amount, currency, effective_at, approval_id"),
        ("ModelRun", "run_id, model_name, model_version, input_snapshot, output_hash, run_time, reviewer"),
    ]
    for name, fields in contracts:
        with st.container(border=True):
            st.markdown(f"**{name}**")
            st.code(fields, language="text")

    st.subheader("Non-negotiable integration controls")
    st.markdown("""
- Preserve source timestamps, currency, exchange, adjustment basis and data provenance.
- Never silently combine delayed snapshots, simulated data and live market feeds.
- Every research signal and valuation must retain model version and input snapshot.
- Portfolio positions and cash movements must reconcile to an auditable ledger.
- Separate research recommendations from order creation and broker execution.
- Enforce tenant, fund, portfolio and user-level authorization at the API/database layer.
- Make writes idempotent and append-only where financial auditability requires it.
""")

elif page == "Institutional Roadmap":
    st.title("Institutional Hedge Fund Roadmap")
    st.caption("Phased development plan. Completion requires implementation evidence and independent testing.")
    phases = [
        ("Phase 0 · Safe foundation", "Current release", [
            "Create an isolated Streamlit integration hub",
            "Publish source/deployment manifest for all five applications",
            "Document shared data contracts and integration boundaries",
        ]),
        ("Phase 1 · Read-only integration", "Next", [
            "Build authenticated read-only adapters for each application",
            "Normalize instrument, currency, market timestamp and portfolio identifiers",
            "Add data freshness, provenance and source-health monitoring",
        ]),
        ("Phase 2 · Portfolio and risk control", "Planned", [
            "Unified positions, cash, exposures and portfolio valuations",
            "Independent NAV reconciliation and valuation exception workflow",
            "Pre-trade and post-trade risk limits; breach escalation",
        ]),
        ("Phase 3 · Fund operations", "Planned", [
            "Unitized NAV, subscriptions, redemptions and investor capital accounts",
            "OMS, broker connectivity, allocation and settlement reconciliation",
            "Fees, expense allocation, corporate actions and multi-currency accounting",
        ]),
        ("Phase 4 · Institutional governance", "Planned", [
            "KYC/AML and investor onboarding controls appropriate to jurisdiction",
            "Role separation, approvals, restricted lists and compliance monitoring",
            "Backup/restore drills, penetration testing, model validation and audit readiness",
        ]),
    ]
    for heading, status, items in phases:
        with st.expander(f"{heading} — {status}", expanded=(status == "Current release" or status == "Next")):
            for item in items:
                st.markdown(f"- {item}")

    st.error("Not a fund administrator, broker OMS, custodian, regulated investment adviser, or investor portal. Do not use this foundation to accept investor money or execute trades.")
    st.caption("Institutional readiness is achieved only after legal/regulatory review, operational controls, independent reconciliation, and documented testing.")

st.divider()
st.caption(f"Platform version {MANIFEST['platform_version']} · Build status: {MANIFEST['build_status']} · Existing applications are not modified.")
