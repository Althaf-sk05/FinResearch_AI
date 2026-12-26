"""Module 3: Financial Statement Analysis (Reported vs Calculated Ratios)."""

import pandas as pd
import streamlit as st

from frontend.api_client import APIError
from frontend.components.charts import build_financial_metrics_bar, get_api_client

st.caption(
    "Analyze income statement, balance sheet, and cash flow figures. "
    "Reported inputs are strictly separated from deterministic calculated ratios."
)

client = get_api_client()

# Optional prefill from uploaded document
try:
    docs = [d for d in client.list_documents() if d["status"] == "processed"]
except APIError as exc:
    st.error(exc.message, title="Backend unavailable")
    st.stop()

prefill: dict = {}
if docs:
    with st.expander("Pre-fill candidate figures from an uploaded report (review before saving)"):
        doc_map = {f"#{d['id']} — {d['original_filename']}": d["id"] for d in docs}
        chosen_doc = st.selectbox("Select processed document", list(doc_map.keys()))
        if st.button("Extract candidate values", icon=":material/auto_awesome:"):
            try:
                extracted = client.extract_financial_candidates(doc_map[chosen_doc])
                st.session_state["fin_prefill"] = extracted
                st.info(extracted["note"])
            except APIError as exc:
                st.error(exc.message, title="Extraction failed")

prefill = st.session_state.get("fin_prefill", {})
fields_prefill = prefill.get("extracted_fields", {})

with st.form("financial_input_form"):
    st.subheader("Enter or verify reported financial statement values")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        company_name = st.text_input("Company name", value=prefill.get("company_name", ""))
    with c2:
        ticker = st.text_input("Ticker (optional)", value="")
    with c3:
        period_label = st.text_input(
            "Financial period", value=prefill.get("period_label") or "FY2025"
        )
    with c4:
        unit = st.text_input("Currency / Unit", value="USD Millions")

    st.markdown("**Income Statement**")
    i1, i2, i3 = st.columns(3)
    with i1:
        revenue = st.number_input(
            "Revenue",
            min_value=0.0,
            value=float(fields_prefill.get("revenue") or 0.0),
            step=1.0,
        )
        include_rev = st.checkbox(
            "Include Revenue", value=fields_prefill.get("revenue") is not None
        )
    with i2:
        prev_revenue = st.number_input(
            "Previous Period Revenue", min_value=0.0, value=0.0, step=1.0
        )
        include_prev_rev = st.checkbox("Include Previous Revenue", value=False)
    with i3:
        net_profit = st.number_input(
            "Net Profit / Income",
            value=float(fields_prefill.get("net_profit") or 0.0),
            step=1.0,
        )
        include_np = st.checkbox(
            "Include Net Profit", value=fields_prefill.get("net_profit") is not None
        )

    st.markdown("**Balance Sheet**")
    b1, b2, b3 = st.columns(3)
    with b1:
        current_assets = st.number_input(
            "Current Assets",
            min_value=0.0,
            value=float(fields_prefill.get("current_assets") or 0.0),
            step=1.0,
        )
        include_ca = st.checkbox(
            "Include Current Assets", value=fields_prefill.get("current_assets") is not None
        )
        total_assets = st.number_input(
            "Total Assets",
            min_value=0.0,
            value=float(fields_prefill.get("total_assets") or 0.0),
            step=1.0,
        )
        include_ta = st.checkbox(
            "Include Total Assets", value=fields_prefill.get("total_assets") is not None
        )
    with b2:
        current_liabilities = st.number_input(
            "Current Liabilities",
            min_value=0.0,
            value=float(fields_prefill.get("current_liabilities") or 0.0),
            step=1.0,
        )
        include_cl = st.checkbox(
            "Include Current Liabilities",
            value=fields_prefill.get("current_liabilities") is not None,
        )
        total_liabilities = st.number_input(
            "Total Liabilities",
            min_value=0.0,
            value=float(fields_prefill.get("total_liabilities") or 0.0),
            step=1.0,
        )
        include_tl = st.checkbox(
            "Include Total Liabilities", value=fields_prefill.get("total_liabilities") is not None
        )
    with b3:
        total_debt = st.number_input(
            "Total Debt",
            min_value=0.0,
            value=float(fields_prefill.get("total_debt") or 0.0),
            step=1.0,
        )
        include_td = st.checkbox(
            "Include Total Debt", value=fields_prefill.get("total_debt") is not None
        )
        shareholders_equity = st.number_input(
            "Shareholders' Equity",
            value=float(fields_prefill.get("shareholders_equity") or 0.0),
            step=1.0,
        )
        include_se = st.checkbox(
            "Include Shareholders' Equity",
            value=fields_prefill.get("shareholders_equity") is not None,
        )

    st.markdown("**Cash Flow Statement**")
    cf1, cf2 = st.columns(2)
    with cf1:
        operating_cash_flow = st.number_input(
            "Operating Cash Flow",
            value=float(fields_prefill.get("operating_cash_flow") or 0.0),
            step=1.0,
        )
        include_ocf = st.checkbox(
            "Include Operating Cash Flow",
            value=fields_prefill.get("operating_cash_flow") is not None,
        )
    with cf2:
        capex = st.number_input("Capital Expenditures", min_value=0.0, value=0.0, step=1.0)
        include_capex = st.checkbox("Include CapEx", value=False)

    analyze_btn = st.form_submit_button("Calculate and save financial analysis", type="primary")

if analyze_btn:
    if not company_name.strip():
        st.warning("Company name is required.")
    else:
        payload = {
            "company_name": company_name.strip(),
            "ticker": ticker.strip() or None,
            "period_label": period_label.strip(),
            "unit": unit.strip(),
            "source_document_id": prefill.get("document_id"),
            "revenue": revenue if include_rev else None,
            "previous_revenue": prev_revenue if include_prev_rev else None,
            "net_profit": net_profit if include_np else None,
            "current_assets": current_assets if include_ca else None,
            "current_liabilities": current_liabilities if include_cl else None,
            "total_assets": total_assets if include_ta else None,
            "total_liabilities": total_liabilities if include_tl else None,
            "total_debt": total_debt if include_td else None,
            "shareholders_equity": shareholders_equity if include_se else None,
            "operating_cash_flow": operating_cash_flow if include_ocf else None,
            "capital_expenditures": capex if include_capex else None,
        }
        try:
            analysis = client.analyze_financials(payload)
            st.session_state["last_financial_analysis"] = analysis
            st.success(
                f"Saved financial analysis for {analysis['company_name']} ({analysis['period_label']})."
            )
        except APIError as exc:
            st.error(exc.message, title="Validation failed")

st.divider()
st.subheader("Saved company analyses")
try:
    companies = [c for c in client.list_companies() if c["available_periods"]]
except APIError as exc:
    st.error(exc.message)
    companies = []

selected_analysis = st.session_state.get("last_financial_analysis")
if companies:
    c_sel1, c_sel2, c_sel3 = st.columns([2, 1, 1], vertical_alignment="bottom")
    with c_sel1:
        comp_map = {f"{c['name']} ({c['ticker'] or 'No ticker'})": c for c in companies}
        picked_comp = comp_map[st.selectbox("Company", list(comp_map.keys()))]
    with c_sel2:
        picked_period = st.selectbox("Period", picked_comp["available_periods"])
    with c_sel3:
        if st.button("Load analysis", width="stretch"):
            try:
                selected_analysis = client.get_company_financials(picked_comp["id"], picked_period)
                st.session_state["last_financial_analysis"] = selected_analysis
            except APIError as exc:
                st.error(exc.message)

if selected_analysis:
    st.markdown(
        f"### {selected_analysis['company_name']} — {selected_analysis['period_label']} "
        f"({selected_analysis['unit']})"
    )
    for warn in selected_analysis.get("warnings", []):
        st.warning(warn)

    tab_rep, tab_calc, tab_chart = st.tabs(
        ["Reported values", "Calculated ratios", "Financial chart"]
    )
    with tab_rep:
        df_rep = pd.DataFrame(selected_analysis["reported_metrics"])
        st.dataframe(
            df_rep[["statement_type", "display_name", "metric_value", "unit", "formula_note"]],
            hide_index=True,
            width="stretch",
            alt="Reported financial statement values",
        )
    with tab_calc:
        df_calc = pd.DataFrame(selected_analysis["calculated_ratios"])
        st.dataframe(
            df_calc[["display_name", "metric_value", "unit", "formula_note", "status_note"]],
            hide_index=True,
            width="stretch",
            alt="Calculated financial ratios and formulas",
        )
    with tab_chart:
        fig = build_financial_metrics_bar(
            selected_analysis["reported_metrics"],
            title=f"{selected_analysis['company_name']} ({selected_analysis['period_label']}) Reported Figures",
        )
        st.plotly_chart(
            fig,
            width="stretch",
            alt=f"Bar chart of reported financial metrics for {selected_analysis['company_name']}",
        )
else:
    st.info("Submit financial statement figures above or select a saved company to view metrics.")
