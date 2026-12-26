"""Module 9: AI Provider & RAG Configuration Settings."""

import streamlit as st

from frontend.api_client import APIError
from frontend.components.charts import get_api_client

st.caption(
    "Configure local Ollama or optional cloud Gemini inference and tune RAG chunking parameters. "
    "API keys are read securely from `.env` and never displayed."
)

client = get_api_client()

try:
    current = client.get_settings()
    providers = client.get_providers_status()
except APIError as exc:
    st.error(exc.message, title="Unable to load settings")
    st.stop()

col_s1, col_s2 = st.columns(2)
with col_s1.container(border=True):
    st.subheader("Local Ollama status")
    ol = providers["ollama"]
    if ol["available"]:
        st.success(ol["message"])
    else:
        st.warning(ol["message"])
    st.caption("Local mode works completely offline without any cloud API key.")

with col_s2.container(border=True):
    st.subheader("Cloud Gemini status")
    gm = providers["gemini"]
    if gm["available"]:
        st.success(gm["message"])
    else:
        st.info(gm["message"])
    st.caption(
        f"GEMINI_API_KEY configured in .env: {'Yes' if current['gemini_api_key_configured'] else 'No'}"
    )

with st.form("settings_form"):
    st.subheader("Runtime AI and RAG configuration")
    c1, c2 = st.columns(2)
    with c1:
        llm_provider = st.selectbox(
            "Default LLM provider",
            ["ollama", "gemini"],
            index=0 if current["llm_provider"] == "ollama" else 1,
        )
        ollama_model = st.text_input("Ollama model name", value=current["ollama_model"])
        gemini_model = st.text_input("Gemini model name", value=current["gemini_model"])
    with c2:
        chunk_size = st.number_input(
            "Chunk size (characters)",
            min_value=200,
            max_value=4000,
            value=int(current["chunk_size"]),
            step=50,
        )
        chunk_overlap = st.number_input(
            "Chunk overlap (characters)",
            min_value=0,
            max_value=1000,
            value=int(current["chunk_overlap"]),
            step=25,
        )
        rag_top_k = st.slider(
            "RAG top-k retrieved chunks",
            min_value=1,
            max_value=20,
            value=int(current["rag_top_k"]),
        )

    st.caption(
        f"Embedding model: `{current['embedding_model']}` | "
        f"Max upload: {current['max_upload_size_mb']} MB | "
        f"Allowed types: {', '.join(current['allowed_extensions'])}"
    )

    save_btn = st.form_submit_button("Save settings", type="primary")

if save_btn:
    try:
        updated = client.update_settings(
            {
                "llm_provider": llm_provider,
                "ollama_model": ollama_model.strip(),
                "gemini_model": gemini_model.strip(),
                "chunk_size": int(chunk_size),
                "chunk_overlap": int(chunk_overlap),
                "rag_top_k": int(rag_top_k),
            }
        )
        st.success(f"Settings saved. Active provider: {updated['llm_provider']}.")
    except APIError as exc:
        st.error(exc.message, title="Invalid settings")
