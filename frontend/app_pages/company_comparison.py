"""Module 4: Multi-Company Comparison with Period & Unit Safeguards."""

import pandas as pd
import streamlit as st

from frontend.api_client import APIError
from frontend.components.charts import build_comparison_bar, get_api_client

st.caption(
    "Compare two or more companies across financial statements, ratios, and risks. "
    "Incompatible reporting periods or missing metrics are flagged explicitly."
)

client = get_api_client()

try:
    companies = [c for c in client.list_companies() if c["available_periods"]]
except APIError as exc:
    st.error(exc.message, title="Unable to load companies")
    st.stop()

if len(companies) < 2:
    st.info(
        "At least two companies with recorded financial statement metrics are required. "
        "Add metrics on the Financial Analysis page first."
    )
    st.stop()

comp_by_label = {
    f"{c['name']} (periods: {', '.join(c['available_periods'])})": c for c in companies
}
selected_labels = st.multiselect(
    "Select 2 or more companies to compare",
    list(comp_by_label.keys()),
    default=list(comp_by_label.keys())[:2],
)

targets: list[dict] = []
if len(selected_labels) >= 2:
    cols = st.columns(len(selected_labels))
    for idx, label in enumerate(selected_labels):
        comp = comp_by_label[label]
        with cols[idx]:
            period = st.selectbox(
                f"{comp['name']} period",
                comp["available_periods"],
                key=f"cmp_period_{comp['id']}",
            )
            targets.append({"company_id": comp["id"], "period_label": period})

include_llm = st.checkbox("Generate AI explanation of key differences", value=False)

if st.button("Run comparison", type="primary", icon=":material/compare_arrows:"):
    if len(targets) < 2:
        st.warning("Select at least two companies.")
    else:
        with st.spinner("Comparing company metrics and risk profiles..."):
            try:
                result = client.compare_companies(
                    {"targets": targets, "include_llm_explanation": include_llm}
                )
                st.session_state["last_comparison"] = result
            except APIError as exc:
                st.error(exc.message, title="Comparison failed")

result = st.session_state.get("last_comparison")
if result:
    if result["period_mismatch_detected"]:
        st.warning(
            "Incompatible reporting periods selected across companies. "
            "Review period labels carefully before drawing conclusions.",
            title="Period Mismatch Detected",
        )
    if result["unit_mismatch_detected"]:
        st.warning(
            "Currency/unit mismatch detected across selected companies.",
            title="Unit Mismatch Detected",
        )

    if result["limitations"]:
        with st.expander("Detected limitations and missing metrics", expanded=True):
            for lim in result["limitations"]:
                st.write(f"- {lim}")

    # Build comparison table
    table_rows = []
    for key in result["comparison_metrics"]:
        row: dict[str, object] = {"Metric": key.replace("_", " ").title()}
        for snap in result["snapshots"]:
            col_name = f"{snap['company_name']} ({snap['period_label'] or 'N/A'})"
            row[col_name] = snap["metrics"].get(key)
        table_rows.append(row)

    st.subheader("Comparison table")
    st.dataframe(
        pd.DataFrame(table_rows),
        hide_index=True,
        width="stretch",
        alt="Side-by-side financial metric comparison across selected companies",
    )

    st.subheader("Visual comparison")
    fig = build_comparison_bar(
        result["snapshots"],
        metric_keys=["revenue", "net_profit", "total_assets", "total_debt", "operating_cash_flow"],
        title="Cross-Company Core Financial Comparison",
    )
    st.plotly_chart(
        fig,
        width="stretch",
        alt="Grouped bar chart comparing revenue, profit, assets, debt, and cash flow across companies",
    )

    st.subheader("Recorded risk highlights by company")
    risk_cols = st.columns(len(result["snapshots"]))
    for idx, snap in enumerate(result["snapshots"]):
        with risk_cols[idx].container(border=True):
            st.markdown(f"**{snap['company_name']}**")
            if snap["risk_highlights"]:
                for item in snap["risk_highlights"]:
                    st.write(f"- {item}")
            else:
                st.caption("No risk assessments recorded yet.")

    if result.get("llm_explanation"):
        with st.container(border=True):
            st.subheader("AI comparison commentary")
            st.markdown(result["llm_explanation"])
