"""Module 5: Context-Aware Financial Q&A RAG Chatbot with Citations."""

import streamlit as st

from frontend.api_client import APIError
from frontend.components.charts import get_api_client

st.caption(
    "Ask questions grounded in your uploaded reports. Answers include source filenames, "
    "page numbers, and excerpts, and explicitly state when evidence is insufficient."
)

client = get_api_client()

try:
    docs = [d for d in client.list_documents() if d["status"] == "processed"]
    sessions = client.list_sessions()
    settings_data = client.get_settings()
except APIError as exc:
    st.error(exc.message, title="Unable to initialize chat workspace")
    st.stop()

with st.sidebar:
    st.subheader("Chat controls")
    if st.button("New research chat", icon=":material/add_comment:", width="stretch"):
        st.session_state["active_chat_session_id"] = None
        st.rerun()

    session_options = {"+ New session (auto-created on send)": None}
    for s in sessions:
        session_options[f"#{s['id']} — {s['title'][:36]}"] = s["id"]

    active_sid = st.session_state.get("active_chat_session_id")
    default_idx = 0
    for idx, sid in enumerate(session_options.values()):
        if sid == active_sid:
            default_idx = idx
            break

    picked_sess_label = st.selectbox(
        "Research session", list(session_options.keys()), index=default_idx
    )
    active_sid = session_options[picked_sess_label]
    st.session_state["active_chat_session_id"] = active_sid

    if active_sid is not None and st.button(
        "Delete current session", icon=":material/delete:", type="secondary", width="stretch"
    ):
        try:
            client.delete_session(active_sid)
            st.session_state["active_chat_session_id"] = None
            st.rerun()
        except APIError as exc:
            st.error(exc.message)

    doc_map = {f"#{d['id']} {d['original_filename']}": d["id"] for d in docs}
    selected_doc_labels = st.multiselect(
        "Filter to specific documents (empty = all)",
        list(doc_map.keys()),
    )
    selected_doc_ids = [doc_map[lbl] for lbl in selected_doc_labels] or None

    provider_choice = st.selectbox(
        "LLM provider",
        ["ollama", "gemini"],
        index=0 if settings_data["llm_provider"] == "ollama" else 1,
    )

if not docs:
    st.info("Upload and process at least one report on the Annual Reports page before chatting.")

# Display existing conversation history
if active_sid is not None:
    try:
        sess_detail = client.get_session(active_sid)
        for msg in sess_detail["messages"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if msg["role"] == "assistant" and msg.get("citations"):
                    with st.expander(f"Sources ({len(msg['citations'])})"):
                        for cit in msg["citations"]:
                            st.caption(
                                f"{cit['original_filename']} | Page {cit['page_number'] or 'N/A'} "
                                f"| Score: {cit['score']}"
                            )
                            st.write(cit["excerpt"])
    except APIError as exc:
        st.error(exc.message, title="Failed to load session history")

prompt = st.chat_input(
    "Ask a financial research question grounded in your uploaded reports",
    submit_mode="disable",
)

if prompt:
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Retrieving relevant document chunks and generating grounded response..."):
            try:
                res = client.ask_question(
                    {
                        "question": prompt,
                        "session_id": active_sid,
                        "document_ids": selected_doc_ids,
                        "provider": provider_choice,
                    }
                )
                st.session_state["active_chat_session_id"] = res["session_id"]
                if not res["sufficient_evidence"]:
                    st.warning("Insufficient evidence in uploaded documents.")
                st.markdown(res["answer"])
                st.caption(
                    f"Provider: {res['provider_used']} ({res['model_used']}) | "
                    f"Latency: {res['latency_ms']} ms"
                )
                if res["citations"]:
                    with st.expander(f"Sources ({len(res['citations'])})"):
                        for cit in res["citations"]:
                            st.caption(
                                f"{cit['original_filename']} | Page {cit['page_number'] or 'N/A'} "
                                f"| Score: {cit['score']}"
                            )
                            st.write(cit["excerpt"])
            except APIError as exc:
                st.error(exc.message, title="RAG request failed")
