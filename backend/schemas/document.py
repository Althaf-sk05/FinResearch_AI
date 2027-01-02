"""Pydantic schemas for document upload, inspection, search, and deletion."""

from datetime import datetime

from pydantic import BaseModel, Field


class DocumentChunkResponse(BaseModel):
    """Single stored text chunk with page provenance."""

    id: int
    chunk_index: int
    page_number: int | None = None
    content: str
    token_estimate: int


class DocumentSummaryItem(BaseModel):
    """Document metadata row returned in lists and uploads."""

    id: int
    company_id: int | None = None
    original_filename: str
    file_type: str
    file_size_bytes: int
    detected_company_name: str | None = None
    reporting_year: int | None = None
    page_count: int
    chunk_count: int
    summary: str | None = None
    status: str
    error_message: str | None = None
    created_at: datetime


class DocumentDetailResponse(DocumentSummaryItem):
    """Detailed document view including chunks."""

    chunks: list[DocumentChunkResponse] = Field(default_factory=list)


class DocumentSearchRequest(BaseModel):
    """Semantic search query against indexed document chunks."""

    query: str = Field(..., min_length=2, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    document_ids: list[int] | None = None


class DocumentSearchHit(BaseModel):
    """Single semantic search hit with source document and page citation."""

    document_id: int
    original_filename: str
    page_number: int | None = None
    chunk_index: int
    company_name: str | None = None
    reporting_year: int | None = None
    content: str
    score: float


class DocumentSearchResponse(BaseModel):
    """Semantic search result set."""

    query: str
    hits: list[DocumentSearchHit]
