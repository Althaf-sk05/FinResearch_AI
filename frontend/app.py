"""Main Streamlit entrypoint and multipage navigation for FinResearch AI."""

from pathlib import Path
import sys

# Ensure the repository root is importable when Streamlit runs this file directly.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from frontend.api_client import APIError
from frontend.components.charts import get_api_client, render_disclaimer_banner

st.set_page_config(
    page_title="FinResearch AI",
    page_icon=":material/query_stats:",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Load subtle optional CSS polish if present
css_path = Path(__file__).resolve().parent / "styles" / "theme.css"
if css_path.is_file():
    st.html(f"<style>{css_path.read_text(encoding='utf-8')}</style>")

pages = {
    "Workspace": [
        st.Page(
            "app_pages/dashboard.py",
            title="Dashboard",
            icon=":material/dashboard:",
            default=True,
            help="Live workspace overview: document counts, AI model readiness, and recent activity.",
        ),
        st.Page(
            "app_pages/annual_reports.py",
            title="Annual Reports",
            icon=":material/description:",
            help="Upload PDF, DOCX, and TXT reports, inspect extracted chunks, and search via RAG.",
        ),
        st.Page(
            "app_pages/research_chat.py",
            title="AI Research Chat",
            icon=":material/chat:",
            help="Ask grounded questions across uploaded financial documents with page citations.",
        ),
    ],
    "Financial Intelligence": [
        st.Page(
            "app_pages/financial_analysis.py",
            title="Financial Analysis",
            icon=":material/analytics:",
            help="Validate income, balance sheet, and cash flow data and compute financial ratios.",
        ),
        st.Page(
            "app_pages/company_comparison.py",
            title="Company Comparison",
            icon=":material/compare_arrows:",
            help="Compare multiple companies across financial periods with mismatch safeguards.",
        ),
        st.Page(
            "app_pages/financial_news.py",
            title="Financial News",
            icon=":material/newspaper:",
            help="Collect public RSS financial news, filter by date, and summarize snippets.",
        ),
        st.Page(
            "app_pages/risk_analysis.py",
            title="Risk Analysis",
            icon=":material/warning:",
            help="Identify evidence-backed financial, liquidity, debt, market, and regulatory risks.",
        ),
    ],
    "Deliverables & System": [
        st.Page(
            "app_pages/research_reports.py",
            title="Research Reports",
            icon=":material/article:",
            help="Generate 10-section research reports and export to Markdown, DOCX, or PDF.",
        ),
        st.Page(
            "app_pages/settings_page.py",
            title="Settings",
            icon=":material/settings:",
            help="Configure local Ollama or optional Gemini models and RAG chunking parameters.",
        ),
    ],
}

current_page = st.navigation(pages, position="sidebar")

with st.sidebar:
    st.markdown("""<div style="display:flex;align-items:center;gap:10px;padding:8px 4px 18px"><div style="background:#dceaff;color:#174c9c;border-radius:11px;padding:8px 11px;font-size:22px;font-weight:800">F</div><div><div style="font-size:17px;font-weight:800;color:#fff">FinResearch AI</div><div style="font-size:10px;letter-spacing:1.4px;color:#b9cbea">RESEARCH WORKSPACE</div></div></div>""", unsafe_allow_html=True)
    st.divider()
    client = get_api_client()
    try:
        health = client.get_health()
        st.caption(
            f"Backend: Connected | Default AI: {str(health['default_llm_provider']).upper()}"
        )
        if health["ollama_status"] == "available":
            st.caption(f"Ollama ({health['ollama_model']}): Ready")
        else:
            st.caption(f"Ollama ({health['ollama_model']}): Unavailable")
    except APIError:
        st.warning("Backend offline. Start FastAPI on port 8000.", title="API Offline")
    render_disclaimer_banner()

st.markdown(f"""<div style="display:flex;align-items:center;gap:14px;margin:0 0 18px 0"><div style="background:#e5efff;color:#245fc9;border-radius:14px;padding:12px 16px;font-size:26px;font-weight:800">▥</div><div><div style="font-size:11px;letter-spacing:1.7px;color:#6d7d96;font-weight:700">FINANCIAL INTELLIGENCE WORKSPACE</div><div style="font-size:32px;line-height:1.2;color:#142744;font-weight:780">{current_page.title}</div></div></div>""", unsafe_allow_html=True)
current_page.run()
