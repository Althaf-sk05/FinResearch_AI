"""Research session management, RAG chat Q&A, and AI document summarization."""

from __future__ import annotations

from sqlalchemy.orm import Session

from ai_engine.embeddings.embedding_service import EmbeddingBackend
from ai_engine.llm.base import LLMMessage
from ai_engine.llm.manager import LLMProviderManager
from ai_engine.prompts.templates import DOCUMENT_SUMMARY_SYSTEM_PROMPT
from ai_engine.rag.pipeline import RAGPipeline
from ai_engine.rag.vector_store import ChromaVectorStore
from backend.core.config import Settings
from backend.core.exceptions import NotFoundError
from backend.models.document import DocumentChunk, UploadedDocument
from backend.models.research import ChatMessage, ResearchSession
from backend.services.document_service import (
    get_document_or_404,
    _get_configured_embedder,
    ensure_document_vectors,
    get_vector_store,
)
from backend.services.settings_service import get_or_create_app_settings


def build_llm_manager(db: Session, settings: Settings) -> LLMProviderManager:
    """Create an LLMProviderManager configured from persisted settings and env secrets."""
    app_cfg = get_or_create_app_settings(db, settings)
    return LLMProviderManager(
        env_settings=settings,
        active_provider=app_cfg.llm_provider,
        ollama_model=app_cfg.ollama_model,
        # The deployment environment is authoritative for the Gemini model.
        # Existing PostgreSQL settings rows may contain the retired pre-deployment model.
        gemini_model=settings.gemini_model,
    )


def create_research_session(
    db: Session,
    title: str,
    company_id: int | None = None,
    active_provider: str | None = None,
    active_model: str | None = None,
) -> ResearchSession:
    """Create and persist a new research session."""
    session = ResearchSession(
        title=title.strip()[:255],
        company_id=company_id,
        active_provider=active_provider,
        active_model=active_model,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def list_research_sessions(db: Session) -> list[ResearchSession]:
    """Return research sessions ordered newest first."""
    return (
        db.query(ResearchSession)
        .order_by(ResearchSession.created_at.desc(), ResearchSession.id.desc())
        .all()
    )


def get_session_or_404(db: Session, session_id: int) -> ResearchSession:
    """Fetch a research session by ID or raise NotFoundError."""
    session = db.query(ResearchSession).filter(ResearchSession.id == session_id).first()
    if session is None:
        raise NotFoundError(f"Research session {session_id} was not found.")
    return session


def delete_research_session(db: Session, session_id: int) -> None:
    """Delete a research session and its chat history."""
    session = get_session_or_404(db, session_id)
    db.delete(session)
    db.commit()


def ask_rag_question(
    db: Session,
    question: str,
    settings: Settings,
    llm_manager: LLMProviderManager,
    session_id: int | None = None,
    document_ids: list[int] | None = None,
    provider_override: str | None = None,
    top_k: int | None = None,
    embedding_service: EmbeddingBackend | None = None,
    vector_store: ChromaVectorStore | None = None,
) -> tuple[ResearchSession, ChatMessage, bool, str]:
    """Run RAG retrieval + LLM generation and persist both user and assistant messages."""
    app_cfg = get_or_create_app_settings(db, settings)
    llm_provider = llm_manager.get_provider(provider_name=provider_override)
    model_name = getattr(llm_provider, "model", "unknown")

    if session_id is None:
        title = question.strip()[:80] + ("..." if len(question.strip()) > 80 else "")
        session = create_research_session(
            db=db,
            title=title,
            active_provider=llm_provider.provider_name,
            active_model=model_name,
        )
    else:
        session = get_session_or_404(db, session_id)
        session.active_provider = llm_provider.provider_name
        session.active_model = model_name

    history = [(msg.role, msg.content) for msg in session.messages]

    embedder = embedding_service or _get_configured_embedder(app_cfg, settings)
    store = vector_store or get_vector_store(settings)
    ensure_document_vectors(
        db=db,
        settings=settings,
        embedder=embedder,
        store=store,
        document_ids=document_ids,
    )
    pipeline = RAGPipeline(
        embedding_service=embedder,
        vector_store=store,
        llm_provider=llm_provider,
    )

    rag_result = pipeline.answer_question(
        question=question,
        top_k=top_k or app_cfg.rag_top_k,
        document_ids=document_ids,
        history=history,
    )

    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=question.strip(),
    )
    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=rag_result.answer,
        citations=rag_result.citations,
        model_used=rag_result.model_used,
        latency_ms=rag_result.latency_ms,
    )
    db.add_all([user_msg, assistant_msg])
    db.commit()
    db.refresh(assistant_msg)

    return session, assistant_msg, rag_result.sufficient_evidence, rag_result.provider_used


def summarize_document_with_llm(
    db: Session,
    document_id: int,
    llm_manager: LLMProviderManager,
    provider_override: str | None = None,
) -> UploadedDocument:
    """Generate and persist an AI summary from a document's stored chunks."""
    doc = get_document_or_404(db, document_id)
    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == doc.id)
        .order_by(DocumentChunk.chunk_index.asc())
        .limit(8)
        .all()
    )
    if not chunks:
        raise NotFoundError("No extracted chunks available to summarize for this document.")

    excerpts = "\n\n".join(f"[Page {c.page_number or 'N/A'}] {c.content}" for c in chunks)[:7000]

    provider = llm_manager.get_provider(provider_name=provider_override)
    response = provider.generate(
        messages=[
            LLMMessage(role="system", content=DOCUMENT_SUMMARY_SYSTEM_PROMPT),
            LLMMessage(
                role="user",
                content=(
                    f"Document: {doc.original_filename}\n"
                    f"Company: {doc.detected_company_name or 'Unknown'}\n"
                    f"Reporting Year: {doc.reporting_year or 'Unknown'}\n\n"
                    f"<document_excerpts>\n{excerpts}\n</document_excerpts>"
                ),
            ),
        ],
        temperature=0.1,
        max_tokens=700,
    )
    doc.summary = response.text
    db.commit()
    db.refresh(doc)
    return doc
