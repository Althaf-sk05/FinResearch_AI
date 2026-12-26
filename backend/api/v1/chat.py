"""RAG chatbot and research session endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ai_engine.embeddings.embedding_service import EmbeddingBackend
from ai_engine.llm.manager import LLMProviderManager
from ai_engine.rag.vector_store import ChromaVectorStore
from backend.api.deps import get_embedder_dep, get_llm_manager_dep, get_vector_store_dep
from backend.core.config import Settings, get_settings
from backend.db.session import get_db
from backend.schemas.chat import (
    AskQuestionRequest,
    AskQuestionResponse,
    ChatMessageResponse,
    CitationItem,
    CreateSessionRequest,
    ResearchSessionDetail,
    ResearchSessionSummary,
)
from backend.services.chat_service import (
    ask_rag_question,
    create_research_session,
    delete_research_session,
    get_session_or_404,
    list_research_sessions,
)

router = APIRouter(prefix="/chat", tags=["Research Chat"])


@router.post(
    "/sessions", response_model=ResearchSessionSummary, status_code=status.HTTP_201_CREATED
)
def create_session(
    payload: CreateSessionRequest,
    db: Session = Depends(get_db),
) -> ResearchSessionSummary:
    """Create a new research session."""
    sess = create_research_session(db=db, title=payload.title, company_id=payload.company_id)
    return ResearchSessionSummary.model_validate(sess, from_attributes=True)


@router.get("/sessions", response_model=list[ResearchSessionSummary])
def get_sessions(db: Session = Depends(get_db)) -> list[ResearchSessionSummary]:
    """List saved research sessions."""
    sessions = list_research_sessions(db)
    return [ResearchSessionSummary.model_validate(s, from_attributes=True) for s in sessions]


@router.get("/sessions/{session_id}", response_model=ResearchSessionDetail)
def get_session_detail(
    session_id: int,
    db: Session = Depends(get_db),
) -> ResearchSessionDetail:
    """Return a research session with its full message history and citations."""
    sess = get_session_or_404(db, session_id)
    return ResearchSessionDetail(
        id=sess.id,
        title=sess.title,
        company_id=sess.company_id,
        active_provider=sess.active_provider,
        active_model=sess.active_model,
        created_at=sess.created_at,
        messages=[
            ChatMessageResponse.model_validate(m, from_attributes=True) for m in sess.messages
        ],
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_session(session_id: int, db: Session = Depends(get_db)) -> None:
    """Delete a research session."""
    delete_research_session(db, session_id)


@router.post("/ask", response_model=AskQuestionResponse)
def ask_question(
    payload: AskQuestionRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    llm_manager: LLMProviderManager = Depends(get_llm_manager_dep),
    embedder: EmbeddingBackend = Depends(get_embedder_dep),
    vector_store: ChromaVectorStore = Depends(get_vector_store_dep),
) -> AskQuestionResponse:
    """Answer a financial question using retrieved document chunks and source citations."""
    session, assistant_msg, sufficient, provider_used = ask_rag_question(
        db=db,
        question=payload.question,
        settings=settings,
        llm_manager=llm_manager,
        session_id=payload.session_id,
        document_ids=payload.document_ids,
        provider_override=payload.provider,
        top_k=payload.top_k,
        embedding_service=embedder,
        vector_store=vector_store,
    )
    citations = [CitationItem(**c) for c in (assistant_msg.citations or [])]
    return AskQuestionResponse(
        session_id=session.id,
        question=payload.question,
        answer=assistant_msg.content,
        sufficient_evidence=sufficient,
        provider_used=provider_used,
        model_used=assistant_msg.model_used or "unknown",
        latency_ms=assistant_msg.latency_ms or 0,
        citations=citations,
    )
