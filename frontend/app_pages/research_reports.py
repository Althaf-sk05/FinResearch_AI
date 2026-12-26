"""Module 8: Research Report Generation & MD/DOCX/PDF Export."""

import streamlit as st

from frontend.api_client import APIError
from frontend.components.charts import get_api_client

st.caption(
    "Generate structured 10-section financial research reports from verified workspace data "
    "and export to Markdown, Word (DOCX), or PDF."
)

client = get_api_client()

try:
    companies = client.list_companies()
    docs = [d for d in client.list_documents() if d["status"] == "processed"]
except APIError as exc:
    st.error(exc.message, title="Unable to load workspace entities")
    st.stop()

with st.form("generate_report_form"):
    report_title = st.text_input(
        "Report title (optional)",
        placeholder="e.g. Synthetic Apex FY2025 Research Report",
    )
    comp_map = {"All / Multi-entity workspace": None}
    for c in companies:
        comp_map[c["name"]] = c["id"]

    c1, c2 = st.columns(2)
    with c1:
        picked_primary = st.selectbox("Primary company", list(comp_map.keys()))
    with c2:
        compare_choices = st.multiselect(
            "Include peer comparison with",
            [c["name"] for c in companies],
        )

    doc_map = {f"#{d['id']} {d['original_filename']}": d["id"] for d in docs}
    picked_docs = st.multiselect("Specific documents (optional)", list(doc_map.keys()))
    use_llm = st.checkbox("Draft Executive Summary with active LLM", value=False)
    gen_btn = st.form_submit_button("Generate 10-section research report", type="primary")

if gen_btn:
    primary_id = comp_map[picked_primary]
    compare_ids = [comp_map[name] for name in compare_choices if comp_map.get(name) is not None]
    doc_ids = [doc_map[lbl] for lbl in picked_docs]
    with st.spinner("Assembling verified data and generating MD, DOCX, and PDF exports..."):
        try:
            created = client.generate_report(
                {
                    "title": report_title.strip() or None,
                    "company_id": primary_id,
                    "compare_company_ids": compare_ids,
                    "document_ids": doc_ids,
                    "use_llm": use_llm,
                }
            )
            st.session_state["selected_report_id"] = created["id"]
            st.success(f"Generated report '{created['title']}' with MD, DOCX, and PDF exports.")
        except APIError as exc:
            st.error(exc.message, title="Report generation failed")

st.divider()
try:
    reports = client.list_reports()
except APIError as exc:
    st.error(exc.message, title="Unable to load reports")
    st.stop()

if not reports:
    st.info("No research reports generated yet. Use the form above to build one.")
    st.stop()

report_map = {f"#{r['id']} — {r['title']}": r["id"] for r in reports}
default_rep_id = st.session_state.get("selected_report_id")
default_idx = 0
for idx, rid in enumerate(report_map.values()):
    if rid == default_rep_id:
        default_idx = idx
        break

picked_rep_label = st.selectbox(
    "Select report to view and export", list(report_map.keys()), index=default_idx
)
rep_id = report_map[picked_rep_label]

try:
    detail = client.get_report(rep_id)
except APIError as exc:
    st.error(exc.message, title="Failed to load report")
    st.stop()

st.subheader("Export formats")
dl1, dl2, dl3 = st.columns(3)
try:
    with dl1:
        st.download_button(
            "Download Markdown (.md)",
            data=client.download_report_bytes(rep_id, "md"),
            file_name=f"finresearch_report_{rep_id}.md",
            mime="text/markdown",
            width="stretch",
        )
    with dl2:
        st.download_button(
            "Download Word (.docx)",
            data=client.download_report_bytes(rep_id, "docx"),
            file_name=f"finresearch_report_{rep_id}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
        )
    with dl3:
        st.download_button(
            "Download PDF (.pdf)",
            data=client.download_report_bytes(rep_id, "pdf"),
            file_name=f"finresearch_report_{rep_id}.pdf",
            mime="application/pdf",
            width="stretch",
        )
except APIError as exc:
    st.error(exc.message, title="Export download failed")

with st.container(border=True):
    st.markdown(detail["markdown_content"])
