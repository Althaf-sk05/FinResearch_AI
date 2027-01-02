"""Module 1: Executive Research Dashboard backed by real application data."""

import pandas as pd
import streamlit as st

from frontend.api_client import APIError
from frontend.components.charts import build_status_donut_figure, get_api_client

st.markdown(
    """
    <div style="background:linear-gradient(115deg,#10264a 0%,#1f4d8e 62%,#3674d7 100%);
    border-radius:18px;padding:25px 28px;margin:0 0 22px;color:white">
      <div style="font-size:11px;letter-spacing:1.8px;font-weight:700;color:#c8dcff">YOUR FINANCIAL COMMAND CENTER</div>
      <div style="font-size:25px;font-weight:760;margin-top:7px;color:#fff">Welcome to FinResearch AI</div>
      <div style="font-size:14px;color:#d8e6ff;margin-top:5px">Turn company reports into clear, evidence-backed financial intelligence.</div>
    </div>
    """,
    unsafe_allow_html=True,
)
st.caption("A live overview of your documents, AI services, and research activity.")

client = get_api_client()

try:
    summary = client.get_dashboard_summary()
    providers = client.get_providers_status()
except APIError as exc:
    st.error(exc.message, title="Unable to load dashboard")
    st.stop()

# KPI row derived strictly from database records
st.markdown("### Workspace overview")
kpi_cols = st.columns(5)
kpis = [
    ("Documents", summary["total_documents"]),
    ("Processed", summary["processed_documents"]),
    ("Research chats", summary["total_sessions"]),
    ("Reports", summary["total_reports"]),
    ("Companies", summary["total_companies"]),
]
for col, (label, value) in zip(kpi_cols, kpis):
    with col:
        st.metric(label, value, border=True)

col_left, col_right = st.columns(2)

with col_left.container(border=True):
    st.subheader("Document processing status")
    breakdown = summary["document_status_breakdown"]
    if summary["total_documents"] > 0:
        fig = build_status_donut_figure(breakdown)
        st.plotly_chart(
            fig,
            width="stretch",
            alt="Distribution of uploaded document processing statuses",
        )
    else:
        st.info("No documents uploaded yet. Upload a PDF, DOCX, or TXT in Annual Reports.")

with col_right.container(border=True):
    st.subheader("AI model availability")
    active = providers["active_provider"]
    st.write(f"**Active provider:** `{active}`")

    ollama = providers["ollama"]
    if ollama["available"]:
        st.success(f"Local Ollama ({ollama['model']}): {ollama['message']}")
    else:
        st.warning(f"Local Ollama ({ollama['model']}): {ollama['message']}")

    gemini = providers["gemini"]
    if gemini["available"]:
        st.success(f"Cloud Gemini ({gemini['model']}): {gemini['message']}")
    else:
        st.info(f"Cloud Gemini ({gemini['model']}): {gemini['message']}")

    st.caption(
        f"Saved News Articles: {summary['total_news_articles']} | "
        f"Risk Assessments: {summary['total_risk_assessments']}"
    )

st.markdown("### Quick actions")
with st.container(horizontal=True):
    if st.button("Upload report", icon=":material/upload_file:"):
        st.switch_page("app_pages/annual_reports.py")
    if st.button("Analyze financials", icon=":material/analytics:"):
        st.switch_page("app_pages/financial_analysis.py")
    if st.button("Open AI chat", icon=":material/chat:"):
        st.switch_page("app_pages/research_chat.py")
    if st.button("Generate report", icon=":material/article:"):
        st.switch_page("app_pages/research_reports.py")

tab_docs, tab_sessions, tab_reports = st.tabs(
    ["Recent documents", "Research sessions", "Generated reports"]
)

with tab_docs:
    if summary["recent_documents"]:
        df_docs = pd.DataFrame(summary["recent_documents"])
        st.dataframe(
            df_docs[
                [
                    "id",
                    "original_filename",
                    "detected_company_name",
                    "reporting_year",
                    "status",
                    "created_at",
                ]
            ],
            hide_index=True,
            width="stretch",
            alt="Recently uploaded financial documents",
        )
    else:
        st.info("No documents uploaded yet.")

with tab_sessions:
    if summary["recent_sessions"]:
        df_sess = pd.DataFrame(summary["recent_sessions"])
        st.dataframe(
            df_sess[["id", "title", "active_provider", "created_at"]],
            hide_index=True,
            width="stretch",
            alt="Recent AI research chat sessions",
        )
    else:
        st.info("No research chat sessions recorded yet.")

with tab_reports:
    if summary["recent_reports"]:
        df_rep = pd.DataFrame(summary["recent_reports"])
        st.dataframe(
            df_rep[["id", "title", "created_at"]],
            hide_index=True,
            width="stretch",
            alt="Recently generated financial research reports",
        )
    else:
        st.info("No research reports generated yet.")
