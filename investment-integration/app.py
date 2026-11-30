from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.adapters import check_all_sources
from core.api_client import API_BASE_ENV, API_TOKEN_ENV, ReadOnlyAPIError, read_only_get
from core.legacy_adapters import LEGACY_READ_ROUTES, read_legacy_get
from core.schema_discovery import inspect_payload_shape
from core.mapping_workbench import RESOURCE_FIELDS, build_mapping_proposal, MappingProposalError
from core.mapping_execution import execute_approved_mapping, MappingExecutionError
from core.governance import evaluate_data_governance
from core.funds import consolidate_fund_exposure
from core.mandates import evaluate_fund_mandates
from core.normalization import NormalizationError, normalize_source_payload
from core.ingestion import ImportError as SourceImportError, import_source_file
from core.dashboard import build_dashboard_summary
from core.analytics import (
    AnalyticsError,
    calculate_relative_risk,
    calculate_return_risk,
    calculate_sector_stress,
    calculate_unitized_nav,
    evaluate_portfolio_limits,
    parse_csv_upload,
    portfolio_snapshot,
    reconcile_nav,
)

MANIFEST = json.loads((ROOT / "integration_manifest.json").read_text(encoding="utf-8"))
modules = MANIFEST["modules"]

# Streamlit Community Cloud secrets are copied into the process environment for
# the adapter layer. Values are never displayed or logged.
for secret_name in [*API_BASE_ENV.values(), *API_TOKEN_ENV.values()]:
    if not os.environ.get(secret_name):
        try:
            secret_value = st.secrets.get(secret_name, "")
            if secret_value:
                os.environ[secret_name] = str(secret_value)
        except Exception:
            pass


def template_bytes(name: str) -> bytes:
    return (ROOT / "templates" / name).read_bytes()


def metric_pct(value: float) -> str:
    return f"{value * 100:,.2f}%"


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
    "Unified Investment Dashboard",
    "Executive Overview",
    "Module Directory",
    "Portfolio & Risk Lab",
    "Multi-Fund Exposure Lab",
    "NAV Reconciliation",
    "Source Data Import Center",
    "Read-only Data API",
    "Adapter Health",
    "Deployment Runbook",
    "Integration Blueprint",
    "Institutional Roadmap",
]
with st.sidebar:
    st.markdown("## INVESTMENT PLATFORM")
    st.caption(f"Integrated Investment Platform · v{MANIFEST['platform_version']}")
    page = st.radio("Workspace", pages, label_visibility="collapsed")
    st.divider()
    st.caption("Safety boundary")
    st.info(
        "Isolated analytical workspace. No source-app writes, broker execution, "
        "or investor-fund handling.",
        icon="🔒",
    )

def save_canonical_dataset(dataset: dict) -> None:
    """Keep the latest validated source/resource snapshot in this browser session."""
    store = st.session_state.setdefault("iip_canonical_datasets", {})
    key = f"{dataset['source_id']}::{dataset['resource']}"
    store[key] = dataset


if page == "Unified Investment Dashboard":
    st.title("Unified Investment Dashboard")
    st.caption("Cross-source view of the latest canonical datasets imported or fetched in this browser session.")
    st.subheader("Five-source integration readiness")
    readiness = [{
        "Application": item["name"],
        "Current interface": item.get("integration_status", "Not verified"),
        "Data boundary": item.get("data_boundary", ""),
    } for item in modules]
    st.dataframe(readiness, use_container_width=True, hide_index=True)
    st.caption("Readiness describes verified interface capability, not a successful live connection. Use Adapter Health for endpoint probes.")
    datasets = list(st.session_state.get("iip_canonical_datasets", {}).values())
    if not datasets:
        st.info("No canonical source data is loaded yet. Use Source Data Import Center or Read-only Data API to validate and load a dataset. Nothing is generated or backfilled automatically.")
        st.stop()
    total_records = sum(int(item.get("record_count", 0)) for item in datasets)
    sources = sorted({item["source_id"] for item in datasets})
    statuses = sorted({item["data_status"] for item in datasets})
    latest = max((item["as_of"] for item in datasets), default="—")
    cols = st.columns(4)
    cols[0].metric("Source/resource datasets", len(datasets))
    cols[1].metric("Canonical records", total_records)
    cols[2].metric("Source applications", len(sources))
    cols[3].metric("Latest as-of", latest)
    st.subheader("Source and provenance coverage")
    coverage = [{
        "Source": item["source_id"], "Resource": item["resource"],
        "Records": item["record_count"], "As-of": item["as_of"],
        "Provenance": item["data_status"].upper(),
        "Validation": item["normalization_status"],
        "Import mode": item.get("import_mode", "read_only_api"),
    } for item in sorted(datasets, key=lambda value: (value["source_id"], value["resource"]))]
    st.dataframe(coverage, use_container_width=True, hide_index=True)
    if "simulated" in statuses:
        st.warning("At least one dataset is explicitly marked SIMULATED. Do not use it as live market or portfolio evidence.")
    if any(status in statuses for status in ("historical", "snapshot", "delayed")):
        st.info("Historical, snapshot or delayed datasets are included. The dashboard does not imply real-time freshness.")
    summary = build_dashboard_summary(datasets)
    st.subheader("Unified investment intelligence")
    intelligence_cols = st.columns(4)
    intelligence_cols[0].metric("Mapped instruments", summary["instrument_count"])
    intelligence_cols[1].metric("Research signals", summary["signal_count"])
    intelligence_cols[2].metric("Latest market marks", len(summary["latest_market_marks"]))
    intelligence_cols[3].metric("Portfolio valuation records", len(summary["portfolio_valuations"]))
    if summary["signal_count"]:
        signal_cols = st.columns(2)
        signal_cols[0].metric("Average signal score", summary["average_signal_score"] or "—")
        signal_cols[1].write("**Signal directions**")
        signal_cols[1].json(summary["signal_direction_counts"])
    else:
        st.caption("No canonical research signals are loaded. Signal counts are never inferred from another source.")
    if summary["latest_market_marks"]:
        st.markdown("**Latest imported market bars by instrument**")
        st.dataframe(summary["latest_market_marks"], use_container_width=True, hide_index=True)
    if summary["portfolio_cost_basis_exposure"]:
        st.markdown("**Portfolio cost-basis exposure (segregated by currency)**")
        st.dataframe(summary["portfolio_cost_basis_exposure"], use_container_width=True, hide_index=True)
    if summary["portfolio_valuations"]:
        st.markdown("**Source portfolio valuation records**")
        st.dataframe(summary["portfolio_valuations"], use_container_width=True, hide_index=True)
    with st.expander("Calculation boundaries and limitations"):
        for limitation in summary["limitations"]:
            st.write(f"• {limitation}")
    st.download_button(
        "Export unified dashboard summary JSON",
        json.dumps(summary, indent=2),
        "unified_investment_dashboard_summary.json",
        "application/json",
    )

    st.subheader("Canonical records")
    selected = st.selectbox("Dataset", [f"{item['source_id']} · {item['resource']}" for item in datasets])
    chosen = next(item for item in datasets if f"{item['source_id']} · {item['resource']}" == selected)
    st.caption(f"As-of {chosen['as_of']} · {chosen['data_status'].upper()} · {chosen['record_count']} record(s)")
    st.dataframe(chosen["records"], use_container_width=True, hide_index=True)
    st.download_button("Export selected canonical dataset", json.dumps(chosen, indent=2),
        f"{chosen['source_id']}_{chosen['resource'].replace('/', '_')}_dashboard.json", "application/json")
    if st.button("Clear session datasets", type="secondary"):
        st.session_state.pop("iip_canonical_datasets", None)
        st.rerun()
    st.caption("Session-scoped only: data is not persisted, merged across currencies, reconciled to official NAV, or independently verified for economic accuracy.")


elif page == "Executive Overview":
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
        ("Portfolio analytics", "Available", "CSV-based holdings and market marks"),
        ("Risk engine", "Available", "Historical return series and drawdown analytics"),
        ("NAV bridge", "Available", "Period movement reconciliation; unverified until reviewed"),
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
        ("06 · Control", "Integrated Investment Platform", "Portfolio marks, concentration, historical risk and NAV bridge."),
    ]
    for title, module, detail in stages:
        with st.container(border=True):
            left, right = st.columns([1, 3])
            left.markdown(f"**{title}**")
            left.caption(module)
            right.write(detail)
    st.warning(
        "This release provides analytical workflows, not a live unified database. Source data must be imported "
        "with timestamps, currency, source and provenance. No external application is modified."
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

elif page == "Portfolio & Risk Lab":
    st.title("Portfolio & Risk Lab")
    st.caption("Import one portfolio's holdings, price marks and daily return series. Calculations are deterministic and do not create trades.")
    st.info("No FX conversion is performed. Mixed-currency holdings are rejected rather than silently combined.")
    left, right = st.columns(2)
    with left:
        st.download_button("Download positions CSV template", template_bytes("positions_template.csv"), "positions_template.csv", "text/csv")
        positions_file = st.file_uploader("Upload holdings / positions CSV", type=["csv"], key="positions_csv")
    with right:
        st.download_button("Download market marks CSV template", template_bytes("prices_template.csv"), "prices_template.csv", "text/csv")
        prices_file = st.file_uploader("Upload price marks CSV", type=["csv"], key="prices_csv")

    if positions_file and prices_file:
        try:
            positions = parse_csv_upload(positions_file.getvalue(), {"portfolio_id", "instrument_id", "ticker", "quantity", "cost_basis", "currency"})
            marks = parse_csv_upload(prices_file.getvalue(), {"instrument_id", "price", "currency", "as_of", "source", "data_status"})
            snapshot = portfolio_snapshot(positions, marks)
            st.subheader(f"Portfolio snapshot · {snapshot['portfolio_id']}")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Market value", f"{snapshot['currency']} {float(snapshot['market_value']):,.2f}")
            c2.metric("Cost value", f"{snapshot['currency']} {float(snapshot['cost_value']):,.2f}")
            c3.metric("Unrealized P&L", f"{snapshot['currency']} {float(snapshot['unrealized_pnl']):,.2f}")
            pnl_pct = (float(snapshot["unrealized_pnl"]) / float(snapshot["cost_value"]) * 100) if float(snapshot["cost_value"]) else 0
            c4.metric("Unrealized return", f"{pnl_pct:,.2f}%")
            st.subheader("Holdings and concentration")
            st.dataframe(snapshot["holdings"], use_container_width=True, hide_index=True)
            st.dataframe(snapshot["sectors"], use_container_width=True, hide_index=True)
            st.caption("Price provenance counts: " + " · ".join(f"{k}: {v}" for k, v in snapshot["data_provenance_counts"].items()))
            st.subheader("Configurable portfolio risk limits")
            limit_cols = st.columns(4)
            max_position = limit_cols[0].number_input("Max single position (%)", min_value=1.0, max_value=100.0, value=20.0, step=1.0)
            max_sector = limit_cols[1].number_input("Max sector weight (%)", min_value=1.0, max_value=100.0, value=35.0, step=1.0)
            max_dd = limit_cols[2].number_input("Max drawdown (%)", min_value=1.0, max_value=100.0, value=20.0, step=1.0)
            max_vol = limit_cols[3].number_input("Max annual volatility (%)", min_value=1.0, max_value=200.0, value=30.0, step=1.0)
            limit_result = evaluate_portfolio_limits(snapshot, max_position_weight_pct=max_position, max_sector_weight_pct=max_sector, max_drawdown_pct=max_dd, max_annual_volatility_pct=max_vol)
            governance = evaluate_data_governance(snapshot, risk_limits=limit_result, max_mark_age_days=3)
            st.subheader("Institutional data & risk gate")
            gate_cols = st.columns(3)
            gate_cols[0].metric("Readiness", governance["status"])
            gate_cols[1].metric("Blocking findings", governance["block_count"])
            gate_cols[2].metric("Review findings", governance["review_count"])
            if governance["status"] == "BLOCKED":
                st.error("Analytical readiness blocked. Resolve data-provenance or risk-limit findings.")
            elif governance["status"] == "REVIEW_REQUIRED":
                st.warning("Operator review required before relying on portfolio analytics.")
            else:
                st.success("Data provenance and configured risk gates passed for analytical use.")
            if governance["findings"]:
                st.dataframe(governance["findings"], use_container_width=True, hide_index=True)
            st.caption(governance["decision_boundary"])
            if limit_result["breach_count"]:
                st.error(f"{limit_result['breach_count']} configured portfolio limit breach(es) detected.")
                st.dataframe(limit_result["breaches"], use_container_width=True, hide_index=True)
            else:
                st.success("No holdings or sector concentration breaches against the configured thresholds.")
            if limit_result["warnings"]:
                st.warning("Some positions use historical or simulated price marks; validate provenance before relying on these results.")
                st.dataframe(limit_result["warnings"], use_container_width=True, hide_index=True)
            st.caption("Drawdown and volatility limits are evaluated when a return series is uploaded below. These controls are configurable monitoring, not regulatory compliance.")
            st.download_button("Export portfolio governance report JSON", json.dumps({"portfolio_snapshot": snapshot, "risk_limits": limit_result, "data_governance": governance}, indent=2), "portfolio_governance_report.json", "application/json")
            st.subheader("Sector scenario stress testing")
            st.caption("Provide one row per sector and scenario. Shock is a percentage price move, e.g. -20 for -20%. Sectors without a row are assumed unchanged.")
            st.download_button("Download sector stress template", template_bytes("sector_stress_template.csv"), "sector_stress_template.csv", "text/csv")
            stress_file = st.file_uploader("Upload scenario sector shocks CSV", type=["csv"], key="sector_stress_csv")
            if stress_file:
                try:
                    shocks = parse_csv_upload(stress_file.getvalue(), {"scenario", "sector", "shock_pct"})
                    stress = calculate_sector_stress(snapshot, shocks)
                    st.dataframe([
                        {k: v for k, v in result.items() if k != "contributors"}
                        for result in stress["results"]
                    ], use_container_width=True, hide_index=True)
                    with st.expander("Stress scenario contributors"):
                        for result in stress["results"]:
                            st.markdown(f"**{result['scenario']}**")
                            st.dataframe(result["contributors"], use_container_width=True, hide_index=True)
                    st.caption(stress["methodology"])
                    st.download_button("Export stress test JSON", json.dumps(stress, indent=2), "portfolio_stress_test.json", "application/json")
                except AnalyticsError as exc:
                    st.error(str(exc))
        except AnalyticsError as exc:
            st.error(str(exc))

    st.divider()
    st.subheader("Historical return risk")
    st.caption("Daily return must be expressed as a decimal: 0.01 means +1%, and -0.02 means -2%.")
    st.download_button("Download daily returns CSV template", template_bytes("returns_template.csv"), "returns_template.csv", "text/csv")
    returns_file = st.file_uploader("Upload daily portfolio returns CSV", type=["csv"], key="returns_csv")
    st.download_button("Download benchmark returns CSV template", template_bytes("benchmark_returns_template.csv"), "benchmark_returns_template.csv", "text/csv")
    benchmark_file = st.file_uploader("Upload benchmark daily returns CSV (optional)", type=["csv"], key="benchmark_returns_csv")
    rf = st.number_input("Annual risk-free rate (%)", min_value=-20.0, max_value=50.0, value=0.0, step=0.25) / 100
    if returns_file:
        try:
            returns = parse_csv_upload(returns_file.getvalue(), {"date", "daily_return"})
            risk = calculate_return_risk(returns, rf)
            cols = st.columns(4)
            cols[0].metric("Annualized return", metric_pct(float(risk["annualized_return"])))
            cols[1].metric("Annualized volatility", metric_pct(float(risk["annualized_volatility"])))
            cols[2].metric("Sharpe ratio", f"{float(risk['sharpe_ratio']):.2f}")
            cols[3].metric("Maximum drawdown", metric_pct(float(risk["max_drawdown"])))
            cols2 = st.columns(3)
            cols2[0].metric("Historical VaR 95%", metric_pct(float(risk["historical_var_95"])))
            cols2[1].metric("Historical CVaR 95%", metric_pct(float(risk["historical_cvar_95"])))
            cols2[2].metric("Observations", int(risk["observations"]))
            limit_result = evaluate_portfolio_limits(snapshot if positions_file and prices_file else {"holdings": [], "sectors": []}, risk, max_position_weight_pct=20.0, max_sector_weight_pct=35.0, max_drawdown_pct=max_dd if positions_file and prices_file else 20.0, max_annual_volatility_pct=max_vol if positions_file and prices_file else 30.0)
            if limit_result["breach_count"]:
                st.error(f"Risk limit breaches including return-series metrics: {limit_result['breach_count']}")
                st.dataframe(limit_result["breaches"], use_container_width=True, hide_index=True)
            cols3 = st.columns(4)
            cols3[0].metric("Sortino ratio", f"{float(risk['sortino_ratio']):.2f}")
            cols3[1].metric("Calmar ratio", f"{float(risk['calmar_ratio']):.2f}")
            cols3[2].metric("Positive days", metric_pct(float(risk["positive_day_ratio"])))
            cols3[3].metric("Worst day", metric_pct(float(risk["worst_day"])))
            st.caption(f"Best day: {metric_pct(float(risk['best_day']))} · Annualized downside deviation: {metric_pct(float(risk['downside_deviation']))}")
            st.caption("Historical descriptive statistics only. They do not forecast future losses or establish regulatory capital adequacy.")
            st.download_button("Export risk metrics JSON", json.dumps(risk, indent=2), "portfolio_risk_metrics.json", "application/json")
            if benchmark_file:
                try:
                    benchmark_rows = parse_csv_upload(benchmark_file.getvalue(), {"date", "daily_return"})
                    relative = calculate_relative_risk(returns, benchmark_rows)
                    st.subheader("Benchmark-relative risk")
                    rel = st.columns(4)
                    rel[0].metric("Beta", f"{float(relative['beta']):.2f}")
                    rel[1].metric("Correlation", f"{float(relative['correlation']):.2f}")
                    rel[2].metric("Tracking error", metric_pct(float(relative["tracking_error"])))
                    rel[3].metric("Information ratio", f"{float(relative['information_ratio']):.2f}")
                    rel2 = st.columns(4)
                    rel2[0].metric("Annualized active return", metric_pct(float(relative["annualized_active_return"])))
                    rel2[1].metric("R-squared", f"{float(relative['r_squared']):.2f}")
                    rel2[2].metric("Up capture", f"{float(relative['up_capture']):.2f}")
                    rel2[3].metric("Down capture", f"{float(relative['down_capture']):.2f}")
                    st.caption(f"Aligned observations: {relative['observations']} · Unmatched portfolio dates: {relative['unmatched_portfolio_dates']} · Unmatched benchmark dates: {relative['unmatched_benchmark_dates']}")
                    st.download_button("Export benchmark-relative metrics JSON", json.dumps(relative, indent=2), "benchmark_relative_risk.json", "application/json")
                except AnalyticsError as exc:
                    st.error(str(exc))
        except AnalyticsError as exc:
            st.error(str(exc))

elif page == "Multi-Fund Exposure Lab":
    st.title("Multi-Fund Exposure Lab")
    st.caption("Consolidate holdings across independent funds while preserving fund-level results and currency boundaries.")
    st.info("No FX conversion is performed. IDR and USD exposures remain in separate buckets; this is not official fund accounting or legal-entity consolidation.")
    left, right = st.columns(2)
    with left:
        st.download_button("Download multi-fund positions template", template_bytes("positions_template.csv"), "multi_fund_positions_template.csv", "text/csv")
        positions_file = st.file_uploader("Upload positions for all funds", type=["csv"], key="multi_fund_positions_csv")
    with right:
        st.download_button("Download market marks template", template_bytes("prices_template.csv"), "multi_fund_prices_template.csv", "text/csv")
        prices_file = st.file_uploader("Upload validated market marks", type=["csv"], key="multi_fund_prices_csv")
    if positions_file and prices_file:
        try:
            positions = parse_csv_upload(positions_file.getvalue(), {"portfolio_id", "instrument_id", "ticker", "quantity", "cost_basis", "currency"})
            marks = parse_csv_upload(prices_file.getvalue(), {"instrument_id", "price", "currency", "as_of", "source", "data_status"})
            report = consolidate_fund_exposure(positions, marks)
            cols = st.columns(3)
            cols[0].metric("Funds", report["fund_count"])
            cols[1].metric("Positions", report["position_count"])
            cols[2].metric("Currency buckets", len(report["currency_exposure"]))
            st.subheader("Fund-level valuation")
            st.dataframe([
                {key: fund[key] for key in ("fund_id", "currency", "market_value", "cost_value", "unrealized_pnl", "holding_count")}
                for fund in report["funds"]
            ], use_container_width=True, hide_index=True)
            st.subheader("Consolidated exposure by currency")
            st.dataframe(report["currency_exposure"], use_container_width=True, hide_index=True)
            st.subheader("Issuer exposure")
            st.dataframe(report["issuer_exposure"], use_container_width=True, hide_index=True)
            st.subheader("Sector exposure")
            st.dataframe(report["sector_exposure"], use_container_width=True, hide_index=True)
            with st.expander("Fund-level holdings and data provenance"):
                for fund in report["funds"]:
                    st.markdown(f"**{fund['fund_id']} · {fund['currency']}**")
                    st.dataframe(fund["holdings"], use_container_width=True, hide_index=True)
            st.caption(report["aggregation_boundary"])
            st.subheader("Fund-specific investment mandate controls")
            st.caption("Define one limit per fund and issuer, sector or reporting currency. Limits are evaluated independently for each fund; they are not netted across funds.")
            st.download_button("Download fund mandate CSV template", template_bytes("fund_mandates_template.csv"), "fund_mandates_template.csv", "text/csv")
            mandate_file = st.file_uploader("Upload fund mandate limits CSV", type=["csv"], key="fund_mandates_csv")
            if mandate_file:
                try:
                    mandate_rows = parse_csv_upload(mandate_file.getvalue(), {"fund_id", "limit_type", "limit_key", "max_weight_pct"})
                    mandate_report = evaluate_fund_mandates(report, mandate_rows)
                    mcols = st.columns(3)
                    mcols[0].metric("Mandates evaluated", mandate_report["mandate_count"])
                    mcols[1].metric("Breaches", mandate_report["breach_count"])
                    mcols[2].metric("Mandate status", mandate_report["status"])
                    if mandate_report["breach_count"]:
                        st.error("One or more fund-specific concentration limits are breached.")
                    else:
                        st.success("All uploaded limits passed against the imported snapshot.")
                    st.dataframe(mandate_report["results"], use_container_width=True, hide_index=True)
                    st.caption(mandate_report["methodology"])
                    st.caption(mandate_report["decision_boundary"])
                    st.download_button("Export mandate monitoring report JSON", json.dumps({"exposure_report": report, "mandate_monitoring": mandate_report}, indent=2), "fund_mandate_monitoring_report.json", "application/json")
                except AnalyticsError as exc:
                    st.error(str(exc))
            st.download_button("Export multi-fund exposure report JSON", json.dumps(report, indent=2), "multi_fund_exposure_report.json", "application/json")
        except AnalyticsError as exc:
            st.error(str(exc))

elif page == "NAV Reconciliation":
    st.title("NAV Reconciliation")
    st.caption("Period NAV bridge from opening NAV and categorized events. This is a control calculation, not fund administration or investor accounting.")
    st.warning("Output is marked CALCULATED · UNVERIFIED. Independent administrator statements, bank/custody reconciliation, unit pricing and approval controls are still required.")
    st.download_button("Download NAV events CSV template", template_bytes("nav_events_template.csv"), "nav_events_template.csv", "text/csv")
    opening_cols = st.columns(3)
    opening_nav = opening_cols[0].number_input("Opening NAV", min_value=0.01, value=100000000.0, step=1000000.0, format="%.2f")
    opening_units = opening_cols[1].number_input("Opening units outstanding", min_value=0.01, value=10000000.0, step=100000.0, format="%.6f")
    currency = opening_cols[2].selectbox("Reporting currency", ["IDR", "USD", "SGD", "EUR", "GBP"])
    nav_file = st.file_uploader("Upload period events CSV", type=["csv"], key="nav_events_csv")
    if nav_file:
        try:
            events = parse_csv_upload(nav_file.getvalue(), {"event_id", "event_type", "amount", "currency", "effective_at", "source"})
            event_currencies = {row["currency"].upper() for row in events}
            if event_currencies != {currency}:
                raise AnalyticsError(f"All events must use reporting currency {currency}; no FX conversion is applied.")
            bridge = reconcile_nav(opening_nav, events)
            unitized = calculate_unitized_nav(opening_nav, opening_units, events)
            st.subheader("NAV bridge")
            cols = st.columns(4)
            cols[0].metric("Opening NAV", f"{currency} {float(bridge['opening_nav']):,.2f}")
            cols[1].metric("Net movement", f"{currency} {float(bridge['net_movement']):,.2f}")
            cols[2].metric("Closing NAV", f"{currency} {float(bridge['closing_nav']):,.2f}")
            cols[3].metric("Events", bridge["event_count"])
            st.subheader("Illustrative unitized NAV")
            unit_cols = st.columns(4)
            unit_cols[0].metric("Opening NAV / unit", f"{currency} {float(unitized['opening_nav_per_unit']):,.6f}")
            unit_cols[1].metric("Closing NAV / unit", f"{currency} {float(unitized['closing_nav_per_unit']):,.6f}")
            unit_cols[2].metric("Closing units", f"{float(unitized['closing_units']):,.6f}")
            unit_cols[3].metric("Unit-price return", f"{float(unitized['unit_price_return_pct']):,.4f}%")
            st.dataframe(unitized["ledger"], use_container_width=True, hide_index=True)
            st.caption(unitized["methodology"])
            st.dataframe([
                {"Movement": "Subscriptions", "Amount": bridge["subscriptions"]},
                {"Movement": "Redemptions", "Amount": bridge["redemptions"]},
                {"Movement": "Realized P&L", "Amount": bridge["realized_pnl"]},
                {"Movement": "Unrealized P&L", "Amount": bridge["unrealized_pnl"]},
                {"Movement": "Realized losses", "Amount": bridge["realized_losses"]},
                {"Movement": "Unrealized losses", "Amount": bridge["unrealized_losses"]},
                {"Movement": "Income", "Amount": bridge["income"]},
                {"Movement": "Expenses", "Amount": bridge["expenses"]},
                {"Movement": "Net movement", "Amount": bridge["net_movement"]},
                {"Movement": "Closing NAV", "Amount": bridge["closing_nav"]},
            ], use_container_width=True, hide_index=True)
            st.error("CALCULATED · UNVERIFIED — do not use as official NAV or investor statement without independent reconciliation and approval.")
            st.download_button("Export NAV reconciliation JSON", json.dumps({"nav_bridge": bridge, "unitized_nav": unitized}, indent=2), "nav_reconciliation.json", "application/json")
        except AnalyticsError as exc:
            st.error(str(exc))

elif page == "Source Data Import Center":
    st.title("Source Data Import Center")
    st.caption("Import CSV exports or versioned JSON envelopes from the five independent source applications. Files are validated in memory; nothing is written back to source applications or a persistent database.")
    st.warning("CSV imports require operator-declared provenance. Do not label data as live unless the source export explicitly proves it is live.")
    source_labels = {m["id"]: m["name"] for m in modules}
    source_id = st.selectbox("Origin application", list(source_labels), format_func=lambda key: source_labels[key])
    selected_module = next((item for item in modules if item["id"] == source_id), {})
    st.caption("Verified source interface: " + selected_module.get("source_interface", "No source interface verified."))
    source_guidance = {
        "ai_equity_research": "Optional GET /api/daily-signal/latest router exists in source code, but deployment exposure is unverified. Use only an exported envelope whose source ID and provenance are confirmed.",
        "tsfa_master_v15": "No read-only HTTP API was identified in the inspected wrapper. Use an operator-exported CSV with canonical columns; do not infer missing dates, returns or currency.",
        "quant_terminal": "Local GET API routes exist, but the server binds to loopback and may fall back to simulated data when CSV files are absent. Do not label output live without checking its source flag.",
        "idx_terminal": "Local GET routes exist, but GitHub Pages hosts only the frontend. The Python API is loopback-only; do not use its POST upload route.",
        "pevc_engine": "Audit-trail and due-diligence CSV exports exist; no read-only API was identified. Proprietary deal/workbook fields require an approved mapping before canonical import.",
    }
    st.info(source_guidance[source_id])
    resources = ["instruments", "market-bars", "research/signals", "portfolios/positions", "portfolios/valuations"]
    resource = st.selectbox("Canonical data type", resources)
    upload = st.file_uploader("Upload source export (CSV or JSON)", type=["csv", "json"], key="source_import_upload")
    csv_as_of = None
    csv_status = None
    if upload and upload.name.lower().endswith(".csv"):
        st.caption("CSV metadata is supplied by the operator and remains explicitly identified as such.")
        csv_as_of = st.text_input("Export as-of timestamp (timezone required)", placeholder="2026-11-30T09:00:00Z")
        csv_status = st.selectbox("Declared data provenance", ["historical", "snapshot", "delayed", "live", "simulated"], index=0)
    if upload and st.button("Validate and normalize import", type="primary"):
        try:
            imported = import_source_file(upload.name, upload.getvalue(), source_id, resource, csv_as_of, csv_status)
            save_canonical_dataset(imported)
            st.success(f"Validated {imported['record_count']} canonical record(s).")
            cols = st.columns(3)
            cols[0].metric("Records", imported["record_count"])
            cols[1].metric("Provenance", imported["data_status"].upper())
            cols[2].metric("Import mode", "JSON envelope" if imported["import_mode"] == "json_envelope" else "CSV + operator metadata")
            st.dataframe(imported["records"], use_container_width=True, hide_index=True)
            st.caption(imported["limitations"])
            st.download_button(
                "Download canonical normalized JSON",
                json.dumps(imported, indent=2),
                f"{source_id}_{resource.replace('/', '_')}_canonical_import.json",
                "application/json",
            )
        except SourceImportError as exc:
            st.error(str(exc))
    with st.expander("Canonical CSV column requirements"):
        required_columns = {
            "instruments": "instrument_id,ticker,exchange,asset_class,currency",
            "market-bars": "instrument_id,timestamp,open,high,low,close,volume,currency,is_adjusted",
            "research/signals": "signal_id,instrument_id,strategy_id,as_of,direction,score,model_version,evidence",
            "portfolios/positions": "portfolio_id,instrument_id,quantity,cost_basis,currency,valuation_time",
            "portfolios/valuations": "portfolio_id,valuation_time,nav,cash,currency,reconciliation_status",
        }
        st.code(required_columns[resource], language="text")
        st.caption("CSV exports must use the canonical column names shown above. Source-specific proprietary column mapping is not guessed or silently inferred.")
    st.info("Session-only import: refresh or close the session and the uploaded data is not retained. No FX conversion, source write, trade execution or fund-accounting posting is performed.")

elif page == "Read-only Data API":
    st.title("Read-only Data API Console")
    st.caption("Fetch normalized records from source APIs only after the source has implemented the documented versioned contract.")
    st.warning("This console performs GET requests only. No POST, PUT, PATCH or DELETE operations exist in this integration client.")
    source_labels = {m["id"]: m["name"] for m in modules}
    source_id = st.selectbox("Source application", list(source_labels), format_func=lambda key: source_labels[key])
    resources = [
        "instruments", "market-bars", "research/signals", "portfolios",
        "portfolios/positions", "portfolios/valuations", "quant/strategies",
        "idx/issuers", "pevc/deals",
    ]
    resource = st.selectbox("Read-only resource", resources)
    query = {}
    path_params = {}
    if resource == "market-bars":
        instrument_id = st.text_input("Instrument ID (optional)", placeholder="IDX:BBCA")
        start_date = st.text_input("Start date (optional)", placeholder="2026-01-01")
        end_date = st.text_input("End date (optional)", placeholder="2026-11-30")
        if instrument_id:
            query["instrument_id"] = instrument_id
        if start_date:
            query["start"] = start_date
        if end_date:
            query["end"] = end_date
    if resource in {"portfolios/positions", "portfolios/valuations"}:
        path_params["portfolio_id"] = st.text_input("Portfolio ID", placeholder="FUND-A")
    base_name = API_BASE_ENV[source_id]
    token_name = API_TOKEN_ENV[source_id]
    configured = bool(os.environ.get(base_name))
    token_configured = bool(os.environ.get(token_name))
    c1, c2 = st.columns(2)
    c1.metric("API endpoint", "Configured" if configured else "Not configured")
    c2.metric("Bearer token", "Configured" if token_configured else "Not configured")
    st.caption(f"Secret names: {base_name} and {token_name}. Secret values are never shown.")
    if st.button("Fetch read-only data", type="primary", disabled=not configured):
        try:
            payload = read_only_get(source_id, resource, query=query, path_params=path_params)
            st.success("Source API contract validated.")
            st.json(payload.get("meta", {}))
            canonical_resources = {"instruments", "market-bars", "research/signals", "portfolios/positions", "portfolios/valuations"}
            if resource in canonical_resources:
                canonical = normalize_source_payload(source_id, resource, payload)
                save_canonical_dataset(canonical)
                st.subheader("Canonical normalized records")
                st.caption(f"{canonical['record_count']} record(s) · {canonical['normalization_status']} · canonical schema {canonical['schema_version']}")
                st.dataframe(canonical["records"], use_container_width=True, hide_index=True)
                st.download_button(
                    "Download canonical normalized records",
                    json.dumps(canonical, indent=2),
                    f"{source_id}_{resource.replace('/', '_')}_canonical.json",
                    "application/json",
                )
            else:
                st.subheader("Raw source data preview")
                st.json(payload.get("data"))
                st.info("This resource has passed the API envelope contract but does not yet have a canonical financial record model.")
            st.download_button(
                "Download validated source envelope",
                json.dumps(payload, indent=2),
                f"{source_id}_{resource.replace('/', '_')}_envelope.json",
                "application/json",
            )
        except (ReadOnlyAPIError, NormalizationError) as exc:
            st.error(str(exc))
    st.divider()
    st.subheader("Legacy source adapters — raw diagnostics")
    st.caption("For verified legacy GET routes that do not yet implement the canonical /v1 contract. Results are raw-only and never enter the unified dashboard.")
    legacy_routes = LEGACY_READ_ROUTES.get(source_id, ())
    if legacy_routes:
        legacy_route = st.selectbox("Legacy GET route", legacy_routes, key="legacy_route")
        if st.button("Fetch legacy raw diagnostics", key="legacy_fetch"):
            try:
                legacy_result = read_legacy_get(source_id, legacy_route)
                st.session_state["iip_last_legacy_diagnostic"] = legacy_result
                st.warning("Raw source response only — schema and provenance are not verified. Do not treat this as investment-ready data.")
                st.json({
                    "source_id": legacy_result["source_id"],
                    "route": legacy_result["route"],
                    "integration_mode": legacy_result["integration_mode"],
                    "canonicalized": legacy_result["canonicalized"],
                    "provenance_verified": legacy_result["provenance_verified"],
                    "limitations": legacy_result["limitations"],
                })
                st.json(legacy_result["data"])
                with st.expander("Observed source schema profile — discovery only"):
                    profile = inspect_payload_shape(legacy_result["data"])
                    st.metric("Observed JSON fields", profile["field_count"])
                    st.caption("No financial field meanings or canonical mappings are inferred.")
                    st.dataframe(profile["fields"], use_container_width=True, hide_index=True)
                    if profile["arrays"]:
                        st.markdown("**Array structure**")
                        st.dataframe(profile["arrays"], use_container_width=True, hide_index=True)
                    st.download_button(
                        "Download observed schema profile",
                        json.dumps(profile, indent=2),
                        f"{source_id}_observed_schema_profile.json",
                        "application/json",
                    )
                st.download_button(
                    "Download raw legacy diagnostic JSON",
                    json.dumps(legacy_result, indent=2),
                    f"{source_id}_legacy_raw_diagnostic.json",
                    "application/json",
                )
            except ReadOnlyAPIError as exc:
                st.error(str(exc))
    else:
        st.info("No legacy HTTP GET route has been verified for this source. Use the Source Data Import Center for reviewed exports; no endpoint is guessed.")

    st.markdown("**Required response envelope**")
    st.code("""{
  "schema_version": "1.0",
  "data": [],
  "meta": {
    "source": "source-system-id",
    "as_of": "2026-11-30T09:00:00Z",
    "data_status": "historical"
  }
}""", language="json")
    st.caption("OpenAPI specification: investment-integration/openapi.yaml. No source endpoint is assumed to exist until it passes this contract.")

elif page == "Source Mapping Workbench":
    st.title("Source Mapping Workbench")
    st.caption("Build an operator-reviewed mapping proposal from an observed legacy payload. This page does not transform, import, persist or write source data.")
    diagnostic = st.session_state.get("iip_last_legacy_diagnostic")
    if not diagnostic:
        st.info("Fetch a legacy raw diagnostic first from Read-only Data API. Its observed payload is retained only in this browser session.")
    else:
        profile = inspect_payload_shape(diagnostic["data"])
        st.write(f"**Source:** {diagnostic['source_id']} · **Route:** {diagnostic['route']}")
        st.metric("Observed paths", profile["field_count"])
        st.warning("Observed names and JSON types are not proof of financial meaning, units, currency, timestamp semantics or provenance. Every mapping requires domain review.")
        resource = st.selectbox("Canonical target resource", list(RESOURCE_FIELDS))
        targets = sorted(RESOURCE_FIELDS[resource])
        paths = ["— not mapped —"] + [item["path"] for item in profile["fields"]]
        proposed = {}
        st.markdown("**Explicit field mapping**")
        for target in targets:
            selected_path = st.selectbox(target, paths, key=f"iip_map_{resource}_{target}")
            if selected_path != "— not mapped —":
                proposed[target] = selected_path
        approved = st.checkbox("I have reviewed the field meanings and approve this proposal for separate implementation review.")
        reviewer = st.text_input("Reviewer identity (required if approved)", disabled=not approved)
        note = st.text_area("Review notes / units / currency / timestamp interpretation")
        if st.button("Validate and create mapping proposal", type="primary"):
            try:
                proposal = build_mapping_proposal(
                    source_id=diagnostic["source_id"], route=diagnostic["route"],
                    resource=resource, observed_profile=profile, mappings=proposed,
                    operator_approved=approved, reviewer=reviewer, review_note=note,
                )
                st.session_state["iip_mapping_proposal"] = proposal
                st.success("Proposal validated. No source records were transformed or imported.")
            except MappingProposalError as exc:
                st.error(str(exc))
        proposal = st.session_state.get("iip_mapping_proposal")
        if proposal:
            st.subheader("Validated mapping proposal")
            st.json(proposal)
            st.download_button(
                "Download mapping proposal JSON", json.dumps(proposal, indent=2),
                f"{diagnostic['source_id']}_{resource.replace('/', '_')}_mapping_proposal.json",
                "application/json",
            )
            st.caption("Even an approved proposal is not an active adapter. Implementation requires a separate code review, semantic/type validation, representative fixtures and CI tests.")

            st.caption("An approved proposal can now be tested against the exact raw diagnostic payload. Execution remains session-only and provenance is explicitly marked unverified.")
            st.subheader("Controlled canonicalization preview")
            as_of = st.text_input("Operator-attested source as-of (timezone required)", value="2026-12-01T06:00:00+08:00", key="iip_mapping_asof")
            data_status = st.selectbox("Operator-attested data status", ["historical", "snapshot", "delayed", "live", "simulated"], key="iip_mapping_status")
            metadata_attested = st.checkbox("I attest that timestamp and data-status metadata are accurate for this raw payload.")
            st.caption("Provide a brief field meaning and unit interpretation for every mapped canonical field.")
            semantic_notes = {}
            for item in proposal["mappings"]:
                target = item["canonical_field"]
                semantic_notes[target] = st.text_input(
                    f"Meaning / unit for {target}", key=f"iip_semantic_{target}",
                    placeholder="Example: closing price in IDR per share; timestamp is exchange-local close",
                )
            if st.button("Run canonical contract validation", type="primary", key="iip_execute_mapping"):
                try:
                    mapped = execute_approved_mapping(
                        payload=diagnostic["data"], proposal=proposal, as_of=as_of,
                        data_status=data_status, metadata_attested=metadata_attested,
                        semantic_attestations=semantic_notes,
                    )
                    st.session_state["iip_mapping_execution_preview"] = mapped
                    st.success("Canonical contract validation passed. Provenance remains operator-attested and unverified.")
                except MappingExecutionError as exc:
                    st.error(str(exc))
            mapped = st.session_state.get("iip_mapping_execution_preview")
            if mapped:
                st.json({
                    "source_id": mapped["source_id"], "resource": mapped["resource"],
                    "record_count": mapped["record_count"], "normalization_status": mapped["normalization_status"],
                    "mapping_execution": mapped["mapping_execution"],
                })
                st.dataframe(mapped["records"], use_container_width=True, hide_index=True)
                st.warning("Do not interpret this as independently verified source data. No persistent database or source application was modified.")
                if st.button("Add validated preview to this session's unified dashboard", key="iip_add_mapped_dataset"):
                    save_canonical_dataset(mapped)
                    st.success("Dataset added to this browser session only.")
                st.download_button(
                    "Download canonical mapping preview JSON", json.dumps(mapped, indent=2),
                    f"{mapped['source_id']}_{mapped['resource'].replace('/', '_')}_canonical_preview.json",
                    "application/json",
                )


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

elif page == "Deployment Runbook":
    st.title("Deployment & Operations Runbook")
    st.caption("Deploy this hub as a new application. Existing five applications remain independent.")
    st.info("Repository: agusbudiantoerp-web/AgusBudianto · Branch: feature/investment-integration-hub-foundation · Main file: investment-integration/app.py")
    st.subheader("1 · Create a separate Streamlit deployment")
    st.markdown("""
1. In Streamlit Community Cloud choose **Create app**.
2. Select repository **agusbudiantoerp-web/AgusBudianto**.
3. Select branch **feature/investment-integration-hub-foundation**.
4. Set main file path to **investment-integration/app.py**.
5. Choose a new, distinct app name/subdomain and deploy.
""")
    st.subheader("2 · Configure API secrets only when source APIs exist")
    st.code("""IIP_AI_EQUITY_API_URL = "https://<approved-api-host>"
IIP_AI_EQUITY_API_TOKEN = "<issued-secret>"
IIP_TSFA_API_URL = "https://<approved-api-host>"
IIP_TSFA_API_TOKEN = "<issued-secret>"
IIP_QUANT_API_URL = "https://<approved-api-host>"
IIP_QUANT_API_TOKEN = "<issued-secret>"
IIP_IDX_API_URL = "https://<approved-api-host>"
IIP_IDX_API_TOKEN = "<issued-secret>"
IIP_PEVC_API_URL = "https://<approved-api-host>"
IIP_PEVC_API_TOKEN = "<issued-secret>" """, language="toml")
    st.warning("Do not enter credentials into GitHub or chat. Do not use the five browser frontend URLs as API URLs. Streamlit Cloud cannot reach a service bound to 127.0.0.1 on a personal PC.")
    st.subheader("3 · Smoke-test after deployment")
    st.markdown("""
- Executive Overview and Module Directory load.
- Adapter Health safely reports Not configured until endpoints are provisioned.
- Portfolio & Risk Lab works with the provided synthetic CSV templates.
- NAV Reconciliation is tested only with synthetic data.
- No source credentials appear in UI, logs or downloads.
- All five original application URLs remain independently accessible.
""")
    st.subheader("4 · Live integration acceptance")
    st.markdown("A source is marked connected only after authenticated HTTPS health and representative read-only data responses pass schema, timestamp, currency and provenance validation. See DEPLOYMENT_RUNBOOK.md and SOURCE_CONNECTIVITY.md in the repository for full requirements.")
    st.caption("This page deploys no source APIs and does not authorize changes to the existing apps or Production.")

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
        ("Phase 1 · Analytical integration", "Implemented in this release", [
            "Portfolio holdings and market-mark import with concentration analytics",
            "Historical return risk: Sharpe, Sortino, Calmar, drawdown, VaR and CVaR",
            "Benchmark-relative analytics: beta, tracking error, information ratio and capture ratios",
            "Configurable concentration limits and sector shock stress scenarios",
            "Period NAV bridge with gain/loss event classification and explicit unverified status",
            "Illustrative unitized NAV with event-time subscriptions/redemptions, outstanding units and unit-price return",
        ]),
        ("Phase 2 · Read-only source integration", "Next", [
            "Authenticated read-only APIs for each source application",
            "Normalize instrument, currency, market timestamp and portfolio identifiers",
            "Data freshness, provenance and source-health monitoring",
        ]),
        ("Phase 3 · Institutional portfolio controls", "Planned", [
            "Validated FX conversion, multi-currency exposures and independent NAV reconciliation",
            "Pre-trade and post-trade risk limits; breach escalation",
            "Persistent PostgreSQL data platform with row-level access controls",
        ]),
        ("Phase 4 · Fund operations", "Planned", [
            "Full investor capital accounts, multi-class unitization, equalization and independent administrator reconciliation",
            "OMS, broker connectivity, allocation and settlement reconciliation",
            "Fees, expense allocation, corporate actions and multi-currency accounting",
        ]),
        ("Phase 5 · Institutional governance", "Planned", [
            "KYC/AML and investor onboarding controls appropriate to jurisdiction",
            "Role separation, approvals, restricted lists and compliance monitoring",
            "Backup/restore drills, penetration testing, model validation and audit readiness",
        ]),
    ]
    for heading, status, items in phases:
        with st.expander(f"{heading} — {status}", expanded=status in {"Current release", "Implemented in this release", "Next"}):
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
