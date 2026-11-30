from __future__ import annotations

import json
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.adapters import check_all_sources

MANIFEST = json.loads((ROOT / "integration_manifest.json").read_text(encoding="utf-8"))
modules = MANIFEST["modules"]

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
.pill {display:inline-block; padding:.18rem .55rem; border-radius:999px;
       border:1px solid rgba(128,128,128,.35); font-size:.72rem;}
</style>
""", unsafe_allow_html=True)

pages = [
    "Executive Overview",
    "Module Directory",
    "Adapter Health",
    "Integration Blueprint",
    "Institutional Roadmap",
]
with st.sidebar:
    st.markdown("## INVESTMENT PLATFORM")
    st.caption("Integrated Investment Platform · Foundation")
    page = st.radio("Workspace", pages, label_visibility="collapsed")
    st.divider()
    st.caption("Safety boundary")
    st.info(
        "Isolated hub. No writes to source applications, no broker execution, "
        "and no investor-fund handling.",
        icon="🔒",
    )

if page == "Executive Overview":
    st.markdown(
        '<div class="hero"><div class="eyebrow">MULTI-ASSET · MULTI-STRATEGY · GOVERNANCE-FIRST</div>'
        '<h1>Integrated Investment Platform</h1><p>One institutional workspace connecting public-market '
        'research, portfolio analytics, quantitative strategies, IDX market intelligence, and private-capital valuation.</p></div>',
        unsafe_allow_html=True,
    )
    st.write("")
    cols = st.columns(4)
    metrics = [
        ("Source modules", str(len(modules)), "Five independent applications"),
        ("Read-only adapters", "Foundation", "Health probes only until APIs are configured"),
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
    st.warning(
        "The five applications remain separate systems. Shared portfolio data, unified market feeds, "
        "authentication federation and database writes are not enabled."
    )

elif page == "Module Directory":
    st.title("Module Directory")
    st.caption("Existing applications remain independent and are opened at their current deployments.")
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

elif page == "Adapter Health":
    st.title("Read-only Adapter Health")
    st.caption(
        "Only configured HTTPS GET /health endpoints are probed. No application records are read, "
        "no credentials are sent, and no write operation is available."
    )
    if st.button("Refresh health checks", type="primary"):
        st.cache_data.clear()
    @st.cache_data(ttl=30, show_spinner=False)
    def load_health():
        return check_all_sources()
    statuses = load_health()
    summary = st.columns(4)
    counts = {
        "Healthy": sum(item["status"] == "healthy" for item in statuses),
        "Not configured": sum(item["status"] == "not_configured" for item in statuses),
        "Unreachable": sum(item["status"] == "unreachable" for item in statuses),
        "Needs attention": sum(item["status"] in {"invalid_config", "unhealthy", "invalid_response", "unknown"} for item in statuses),
    }
    for col, (label, value) in zip(summary, counts.items()):
        col.metric(label, value)
    st.divider()
    for item in statuses:
        module = next((m for m in modules if m["id"] == item["source_id"]), None)
        title = module["name"] if module else item["source_id"]
        with st.container(border=True):
            left, middle, right = st.columns([2, 1, 3])
            left.markdown(f"**{title}**")
            left.caption(item["endpoint"] or "Endpoint not configured")
            middle.write(item["status"].replace("_", " ").title())
            right.caption(item["detail"])
            if item["latency_ms"] is not None:
                right.caption(f"Latency: {item['latency_ms']} ms")
    st.info(
        "Endpoint configuration is intentionally externalized. Set IIP_*_API_URL values only after "
        "a source application exposes a documented, authenticated, read-only API with a health route."
    )

elif page == "Integration Blueprint":
    st.title("Integration Blueprint")
    st.caption("Target architecture. Shared services are not yet deployed.")
    st.subheader("System topology")
    st.code("""
IDX Terminal ───────┐
Quant Terminal ─────┤
AI Equity Research ─┼──> Read-only adapters / versioned contracts
TSFA Master ────────┤                 │
PE/VC Engine ───────┘                 v
                           Shared Data Platform
                        (PostgreSQL + object store)
                                    │
                                    v
                        Fund Operations & Governance
                 (NAV, OMS, reconciliation, compliance)
""", language="text")

    st.subheader("Canonical contracts")
    contracts = [
        ("Instrument", "instrument_id, ticker, exchange, asset_class, currency, issuer_id"),
        ("MarketBar", "instrument_id, timestamp, OHLCV, currency, source, is_adjusted, data_status"),
        ("ResearchSignal", "signal_id, instrument_id, strategy_id, as_of, score, direction, model_version"),
        ("PortfolioPosition", "portfolio_id, instrument_id, quantity, cost_basis, currency, valuation_time"),
        ("PortfolioValuation", "portfolio_id, valuation_time, nav, cash, currency, source, reconciliation_status"),
        ("Order & Fill", "order_id, portfolio_id, instrument_id, side, quantity, limit_price, status, broker_ref"),
        ("FundLedgerEvent", "event_id, fund_id, investor_id, event_type, amount, currency, effective_at, approval_id"),
        ("ModelRun", "run_id, model_name, model_version, input_snapshot, output_hash, run_time, reviewer"),
    ]
    for name, fields in contracts:
        with st.container(border=True):
            st.markdown(f"**{name}**")
            st.code(fields, language="text")
    st.subheader("Integration controls")
    st.markdown("""
- Preserve source timestamps, currency, exchange, adjustment basis and data provenance.
- Distinguish live, delayed, historical, snapshot and simulated data.
- Retain model version and input snapshot for every signal and valuation.
- Reconcile positions and cash movements to an auditable ledger.
- Separate research recommendations from order creation and broker execution.
- Enforce tenant, fund, portfolio and user authorization at API/database layers.
- Make financial writes idempotent and append-only where required.
""")

elif page == "Institutional Roadmap":
    st.title("Institutional Hedge Fund Roadmap")
    st.caption("Completion requires implementation evidence and independent testing.")
    phases = [
        ("Phase 0 · Safe foundation", "Current release", [
            "Isolated Streamlit integration hub and source manifest",
            "Canonical contracts and validation tests",
            "Read-only adapter health framework and CI pipeline",
        ]),
        ("Phase 1 · Read-only integration", "Next", [
            "Authenticated read-only APIs for each source application",
            "Normalize instrument, currency, market timestamp and portfolio identifiers",
            "Data freshness, provenance and source-health monitoring",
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
        with st.expander(f"{heading} — {status}", expanded=status in {"Current release", "Next"}):
            for item in items:
                st.markdown(f"- {item}")
    st.error(
        "Not a fund administrator, broker OMS, custodian, regulated investment adviser, or investor portal. "
        "Do not use this foundation to accept investor money or execute trades."
    )
    st.caption("Institutional readiness requires legal/regulatory review, independent reconciliation, security review and documented controls.")

st.divider()
st.caption(
    f"Platform version {MANIFEST['platform_version']} · Build status: {MANIFEST['build_status']} · "
    "Existing applications are not modified."
)
