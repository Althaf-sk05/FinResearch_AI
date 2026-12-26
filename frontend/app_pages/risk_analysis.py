"""Module 7: Evidence-Backed Risk Analysis."""

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import APIError
from frontend.components.charts import get_api_client

st.caption(
    "Identify financial, liquidity, debt, operational, market, and regulatory risks "
    "with explicit supporting evidence, sources, and uncertainty notes."
)

client = get_api_client()

try:
    companies = client.list_companies()
    docs = [d for d in client.list_documents() if d["status"] == "processed"]
except APIError as exc:
    st.error(exc.message, title="Unable to load risk context")
    st.stop()

with st.form("risk_analyze_form"):
    c1, c2 = st.columns(2)
    comp_map = {"None (documents only)": None}
    for c in companies:
        comp_map[c["name"]] = c["id"]

    with c1:
        picked_comp = st.selectbox("Target company", list(comp_map.keys()))
    with c2:
        doc_map = {f"#{d['id']} {d['original_filename']}": d["id"] for d in docs}
        picked_docs = st.multiselect("Specific documents (optional)", list(doc_map.keys()))

    opt1, opt2 = st.columns(2)
    with opt1:
        include_news = st.checkbox("Include saved financial news signals", value=True)
    with opt2:
        use_llm = st.checkbox("Also synthesize risks using active LLM", value=False)

    run_risk = st.form_submit_button("Run evidence-backed risk analysis", type="primary")

if run_risk:
    comp_id = comp_map[picked_comp]
    doc_ids = [doc_map[lbl] for lbl in picked_docs] or None
    if comp_id is None and not doc_ids:
        st.warning("Select a company or at least one uploaded document.")
    else:
        with st.spinner("Evaluating financial ratios, document disclosures, and news signals..."):
            try:
                created = client.analyze_risks(
                    {
                        "company_id": comp_id,
                        "document_ids": doc_ids,
                        "include_news": include_news,
                        "use_llm": use_llm,
                    }
                )
                st.success(f"Recorded {len(created)} evidence-backed risk assessment(s).")
            except APIError as exc:
                st.error(exc.message, title="Risk analysis failed")

st.divider()
filter_comp_lbl = st.selectbox(
    "Filter displayed risks by company", ["All"] + [c["name"] for c in companies]
)
filter_cid = comp_map.get(filter_comp_lbl) if filter_comp_lbl != "All" else None

try:
    risks = client.list_risks(company_id=filter_cid)
except APIError as exc:
    st.error(exc.message, title="Unable to load saved risks")
    st.stop()

if not risks:
    st.info("No risk assessments recorded yet. Run an analysis above.")
    st.stop()

df_risks = pd.DataFrame(risks)
counts = df_risks.groupby(["category", "severity"]).size().reset_index(name="Count")
fig = px.bar(
    counts,
    x="category",
    y="Count",
    color="severity",
    title="Recorded Risk Assessments by Category and Severity",
)
fig.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10))
st.plotly_chart(
    fig,
    width="stretch",
    alt="Bar chart showing count of recorded risks grouped by category and severity",
)

for r in risks:
    sev = r["severity"].upper()
    with st.container(border=True):
        st.markdown(f"**[{sev}] {r['category'].title()} Risk** — {r['description']}")
        st.write(f"**Supporting Evidence:** {r['supporting_evidence']}")
        st.caption(
            f"Source: {r['source_reference']}"
            + (f" | Relevant Metric: {r['relevant_metric']}" if r.get("relevant_metric") else "")
        )
        st.info(f"Uncertainty & Limitations: {r['uncertainty_note']}")
