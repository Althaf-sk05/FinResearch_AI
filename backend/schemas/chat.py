"""Pydantic schemas for Research Sessions, RAG Chat Q&A, and LLM provider status."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class CitationItem(BaseModel):
    """Verifiable source citation returned with an assistant answer."""

    document_id: int
    original_filename: str
    page_number: int | None = None
    chunk_index: int
    score: float
    excerpt: str


class ChatMessageResponse(BaseModel):
    """Single message within a research chat session."""

    id: int
    role: str
    content: str
    citations: list[CitationItem] | None = None
    model_used: str | None = None
    latency_ms: int | None = None
    created_at: datetime


class ResearchSessionSummary(BaseModel):
    """Research session list item."""

    id: int
    title: str
    company_id: int | None = None
    active_provider: str | None = None
    active_model: str | None = None
    created_at: datetime


class ResearchSessionDetail(ResearchSessionSummary):
    """Full research session including message history."""

    messages: list[ChatMessageResponse] = Field(default_factory=list)


class CreateSessionRequest(BaseModel):
    """Create a new persistent research conversation."""

    title: str = Field(..., min_length=1, max_length=255)
    company_id: int | None = None


class AskQuestionRequest(BaseModel):
    """Question payload for the context-aware RAG chatbot."""

    question: str = Field(..., min_length=2, max_length=2000)
    session_id: int | None = None
    document_ids: list[int] | None = None
    provider: Literal["ollama", "gemini"] | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)


class AskQuestionResponse(BaseModel):
    """Grounded RAG answer with session reference and source citations."""

    session_id: int
    question: str
    answer: str
    sufficient_evidence: bool
    provider_used: str
    model_used: str
    latency_ms: int
    citations: list[CitationItem]


class ProviderInfo(BaseModel):
    """Availability status of an individual LLM provider."""

    available: bool
    model: str
    message: str


class ProvidersStatusResponse(BaseModel):
    """Combined status for local and cloud LLM providers."""

    active_provider: str
    ollama: ProviderInfo
    gemini: ProviderInfo
