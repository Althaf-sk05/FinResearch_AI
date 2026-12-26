"""Document upload, inspection, summarization, semantic search, and deletion endpoints."""

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from ai_engine.embeddings.embedding_service import EmbeddingBackend
from ai_engine.llm.manager import LLMProviderManager
from ai_engine.rag.vector_store import ChromaVectorStore
from backend.api.deps import get_embedder_dep, get_llm_manager_dep, get_vector_store_dep
from backend.core.config import Settings, get_settings
from backend.db.session import get_db
from backend.schemas.document import (
    DocumentChunkResponse,
    DocumentDetailResponse,
    DocumentSearchHit,
    DocumentSearchRequest,
    DocumentSearchResponse,
    DocumentSummaryItem,
)
from backend.services.chat_service import summarize_document_with_llm
from backend.services.document_service import (
    delete_document_safely,
    get_document_or_404,
    ingest_document,
    list_documents,
    search_documents,
)

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentSummaryItem, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    company_name: str | None = Form(default=None),
    reporting_year: int | None = Form(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    embedder: EmbeddingBackend = Depends(get_embedder_dep),
    vector_store: ChromaVectorStore = Depends(get_vector_store_dep),
) -> DocumentSummaryItem:
    """Upload, validate, parse, chunk, and index a PDF, DOCX, or TXT document."""
    raw_bytes = await file.read()
    doc = ingest_document(
        db=db,
        filename=file.filename or "document",
        content=raw_bytes,
        settings=settings,
        company_name=company_name,
        reporting_year=reporting_year,
        embedding_service=embedder,
        vector_store=vector_store,
    )
    return DocumentSummaryItem.model_validate(doc, from_attributes=True)


@router.get("", response_model=list[DocumentSummaryItem])
def get_documents(db: Session = Depends(get_db)) -> list[DocumentSummaryItem]:
    """List all uploaded documents and their processing statuses."""
    docs = list_documents(db)
    return [DocumentSummaryItem.model_validate(d, from_attributes=True) for d in docs]


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document_detail(
    document_id: int,
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    """Return document metadata, summary, and extracted page-numbered chunks."""
    doc = get_document_or_404(db, document_id)
    return DocumentDetailResponse(
        id=doc.id,
        company_id=doc.company_id,
        original_filename=doc.original_filename,
        file_type=doc.file_type,
        file_size_bytes=doc.file_size_bytes,
        detected_company_name=doc.detected_company_name,
        reporting_year=doc.reporting_year,
        page_count=doc.page_count,
        chunk_count=doc.chunk_count,
        summary=doc.summary,
        status=doc.status,
        error_message=doc.error_message,
        created_at=doc.created_at,
        chunks=[
            DocumentChunkResponse.model_validate(c, from_attributes=True)
            for c in sorted(doc.chunks, key=lambda item: item.chunk_index)
        ],
    )


@router.post("/{document_id}/summarize", response_model=DocumentSummaryItem)
def summarize_document(
    document_id: int,
    provider: Literal["ollama", "gemini"] | None = Query(default=None),
    db: Session = Depends(get_db),
    llm_manager: LLMProviderManager = Depends(get_llm_manager_dep),
) -> DocumentSummaryItem:
    """Generate an AI summary for an indexed document using the active LLM provider."""
    doc = summarize_document_with_llm(
        db=db,
        document_id=document_id,
        llm_manager=llm_manager,
        provider_override=provider,
    )
    return DocumentSummaryItem.model_validate(doc, from_attributes=True)


@router.post("/search", response_model=DocumentSearchResponse)
def search_indexed_documents(
    payload: DocumentSearchRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    embedder: EmbeddingBackend = Depends(get_embedder_dep),
    vector_store: ChromaVectorStore = Depends(get_vector_store_dep),
) -> DocumentSearchResponse:
    """Perform source-aware semantic retrieval across uploaded documents."""
    hits = search_documents(
        db=db,
        query=payload.query,
        settings=settings,
        top_k=payload.top_k,
        document_ids=payload.document_ids,
        embedding_service=embedder,
        vector_store=vector_store,
    )
    return DocumentSearchResponse(
        query=payload.query,
        hits=[
            DocumentSearchHit(
                document_id=h.document_id,
                original_filename=h.original_filename,
                page_number=h.page_number,
                chunk_index=h.chunk_index,
                company_name=h.company_name,
                reporting_year=h.reporting_year,
                content=h.content,
                score=h.score,
            )
            for h in hits
        ],
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    vector_store: ChromaVectorStore = Depends(get_vector_store_dep),
) -> None:
    """Delete a document from disk, SQLite, and ChromaDB."""
    delete_document_safely(
        db=db, document_id=document_id, settings=settings, vector_store=vector_store
    )
