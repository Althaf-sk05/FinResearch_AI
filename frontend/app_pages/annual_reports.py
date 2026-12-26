"""Module 2: Annual Report Intelligence (Upload, Extraction, Inspection, Search)."""

import pandas as pd
import streamlit as st

from frontend.api_client import APIError
from frontend.components.charts import get_api_client

st.caption(
    "Upload PDF, DOCX, or TXT financial reports to extract text and tables, "
    "preserve page numbers, and index chunks into ChromaDB."
)

client = get_api_client()

with st.expander("Upload a new financial document", expanded=True):
    with st.form("upload_doc_form", clear_on_submit=True):
        uploaded_file = st.file_uploader(
            "Select financial report (PDF, DOCX, TXT)",
            type=["pdf", "docx", "txt"],
        )
        col1, col2 = st.columns(2)
        with col1:
            company_override = st.text_input(
                "Company name (optional override)",
                placeholder="e.g. Synthetic Apex Corp",
            )
        with col2:
            year_override = st.number_input(
                "Reporting year (optional, 0 = auto-detect)",
                min_value=0,
                max_value=2100,
                value=0,
                step=1,
            )
        submitted = st.form_submit_button("Upload and index document", type="primary")

    if submitted:
        if uploaded_file is None:
            st.warning("Please choose a PDF, DOCX, or TXT file first.")
        else:
            with st.spinner("Extracting text, tables, and generating embeddings..."):
                try:
                    res = client.upload_document(
                        filename=uploaded_file.name,
                        file_bytes=uploaded_file.getvalue(),
                        content_type=uploaded_file.type or "application/octet-stream",
                        company_name=company_override or None,
                        reporting_year=int(year_override) if year_override > 0 else None,
                    )
                    if res["status"] == "processed":
                        st.success(
                            f"Processed '{res['original_filename']}' "
                            f"({res['page_count']} pages, {res['chunk_count']} chunks)."
                        )
                    else:
                        st.error(
                            res.get("error_message") or "Document processing failed.",
                            title="Processing failed",
                        )
                except APIError as exc:
                    st.error(exc.message, title="Upload rejected")

st.divider()

try:
    documents = client.list_documents()
except APIError as exc:
    st.error(exc.message, title="Failed to load documents")
    st.stop()

if not documents:
    st.info("No documents uploaded yet. Use the uploader above to get started.")
    st.stop()

st.subheader("Uploaded documents")
df_docs = pd.DataFrame(documents)
st.dataframe(
    df_docs[
        [
            "id",
            "original_filename",
            "file_type",
            "detected_company_name",
            "reporting_year",
            "page_count",
            "chunk_count",
            "status",
            "error_message",
        ]
    ],
    hide_index=True,
    width="stretch",
    alt="Uploaded annual reports and processing status",
)

doc_labels = {f"#{d['id']} — {d['original_filename']} ({d['status']})": d["id"] for d in documents}
selected_label = st.selectbox("Inspect or manage document", list(doc_labels.keys()))
selected_id = doc_labels[selected_label]

col_act1, col_act2 = st.columns([1, 1])
with col_act1:
    if st.button("Generate AI summary", icon=":material/summarize:", width="stretch"):
        with st.spinner("Summarizing document with active LLM..."):
            try:
                updated = client.summarize_document(selected_id)
                st.success("Document summary updated.")
                st.write(updated["summary"])
            except APIError as exc:
                st.error(exc.message, title="Summarization error")

with col_act2:
    if st.button("Delete document", icon=":material/delete:", type="secondary", width="stretch"):
        try:
            client.delete_document(selected_id)
            st.success("Document deleted from disk, database, and vector store.")
            st.rerun()
        except APIError as exc:
            st.error(exc.message, title="Delete failed")

try:
    detail = client.get_document_detail(selected_id)
except APIError as exc:
    st.error(exc.message, title="Could not load document chunks")
    st.stop()

with st.container(border=True):
    st.markdown(f"**Summary:** {detail.get('summary') or 'No summary generated yet.'}")
    if detail["error_message"]:
        st.error(detail["error_message"], title="Processing error")

    if detail["chunks"]:
        page_options = sorted({c["page_number"] for c in detail["chunks"] if c["page_number"]})
        if page_options:
            picked_page = st.selectbox("Filter chunks by page", ["All"] + page_options)
        else:
            picked_page = "All"

        visible_chunks = [
            c for c in detail["chunks"] if picked_page == "All" or c["page_number"] == picked_page
        ]
        for chunk in visible_chunks[:25]:
            with st.expander(
                f"Chunk #{chunk['chunk_index']} | Page {chunk['page_number'] or 'N/A'} "
                f"(~{chunk['token_estimate']} tokens)"
            ):
                st.text(chunk["content"])

st.divider()
st.subheader("Semantic chunk search")
with st.form("doc_search_form"):
    search_query = st.text_input(
        "Search across indexed reports",
        placeholder="e.g. operating cash flow or liquidity risks",
    )
    top_k = st.slider("Results to retrieve", min_value=1, max_value=15, value=5)
    run_search = st.form_submit_button("Search documents")

if run_search and search_query.strip():
    with st.spinner("Running semantic retrieval..."):
        try:
            results = client.search_documents(query=search_query.strip(), top_k=top_k)
            if not results["hits"]:
                st.info("No matching chunks found.")
            else:
                for hit in results["hits"]:
                    with st.container(border=True):
                        st.caption(
                            f"Source: {hit['original_filename']} | "
                            f"Page {hit['page_number'] or 'N/A'} | Similarity: {hit['score']}"
                        )
                        st.write(hit["content"])
        except APIError as exc:
            st.error(exc.message, title="Search failed")
