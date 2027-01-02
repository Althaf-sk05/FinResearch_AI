"""Document ingestion, extraction (PDF/DOCX/TXT + tables), chunking, and deletion."""

from __future__ import annotations

import logging
import re
import uuid
from functools import lru_cache
from pathlib import Path

from sqlalchemy.orm import Session

from ai_engine.embeddings.embedding_service import (
    EmbeddingBackend,
    GeminiEmbeddingService,
    SentenceTransformerEmbeddingService,
)
from ai_engine.rag.chunker import DocumentChunkData, PageContent, chunk_document_pages, clean_text
from ai_engine.rag.vector_store import ChromaVectorStore, RetrievedChunk
from backend.core.config import Settings
from backend.core.exceptions import NotFoundError, ValidationError
from backend.models.company import Company
from backend.models.document import DocumentChunk, UploadedDocument
from backend.services.settings_service import get_or_create_app_settings

logger = logging.getLogger(__name__)

_COMPANY_SUFFIX_PATTERN = re.compile(
    r"^([A-Z][A-Za-z0-9&.,'\-\s]{2,80}?\b(?:Inc\.?|Corp\.?|Corporation|Ltd\.?|Limited|PLC|LLC|Group|Holdings))\b"
)
_YEAR_PATTERN = re.compile(r"\b(20[0-3][0-9])\b")


@lru_cache(maxsize=8)
def get_embedding_service(
    model_name: str,
    provider: str = "local",
    api_key: str | None = None,
    gemini_model: str = "gemini-embedding-001",
) -> EmbeddingBackend:
    """Cache the selected local or Gemini embedding service."""
    if provider == "gemini":
        return GeminiEmbeddingService(api_key=api_key, model_name=gemini_model)
    return SentenceTransformerEmbeddingService(model_name=model_name)


def _get_configured_embedder(app_cfg, settings: Settings) -> EmbeddingBackend:
    """Resolve the configured embedding backend without loading local weights in cloud mode."""
    api_key = (
        settings.gemini_api_key.get_secret_value()
        if settings.gemini_api_key is not None
        else None
    )
    return get_embedding_service(
        app_cfg.embedding_model,
        provider=settings.embedding_provider,
        api_key=api_key,
        gemini_model=settings.gemini_embedding_model,
    )


def get_vector_store(settings: Settings) -> ChromaVectorStore:
    """Create a persistent ChromaVectorStore configured from Settings."""
    return ChromaVectorStore(
        persist_directory=settings.vectorstore_dir,
        collection_name=settings.chroma_collection_name,
    )


def ensure_document_vectors(
    db: Session,
    settings: Settings,
    embedder: EmbeddingBackend,
    store: ChromaVectorStore,
    document_ids: list[int] | None = None,
) -> int:
    """Rebuild missing or incomplete Chroma vectors from durable PostgreSQL chunks."""
    documents_query = db.query(UploadedDocument).filter(UploadedDocument.status == "processed")
    if document_ids:
        documents_query = documents_query.filter(UploadedDocument.id.in_(document_ids))

    repaired = 0
    for document in documents_query.all():
        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == document.id)
            .order_by(DocumentChunk.chunk_index.asc())
            .all()
        )
        if not chunks:
            continue
        if store.document_count(document.id) == len(chunks):
            continue

        # ChromaDB is ephemeral on Render free instances; PostgreSQL is the durable
        # source of truth. Replace any partial/stale vectors for this document.
        store.delete_document_chunks(document.id)
        chunk_data = [
            DocumentChunkData(
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number or 1,
                content=chunk.content,
                token_estimate=chunk.token_estimate,
            )
            for chunk in chunks
        ]
        vectors = embedder.embed_documents([chunk.content for chunk in chunks])
        store.add_chunks(
            document_id=document.id,
            original_filename=document.original_filename,
            company_name=document.detected_company_name,
            reporting_year=document.reporting_year,
            chunks=chunk_data,
            embeddings=vectors,
        )
        repaired += 1
        logger.info("Rebuilt %s vector(s) for document %s", len(chunks), document.id)

    return repaired


def sanitize_filename(filename: str) -> str:
    """Strip directory paths and replace unsafe characters with underscores."""
    base_name = Path(filename or "").name.strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base_name)
    cleaned = cleaned.strip("._")
    if not cleaned:
        raise ValidationError("Uploaded file must have a valid filename.")
    return cleaned[:180]


def validate_upload(filename: str, content: bytes, settings: Settings) -> tuple[str, str]:
    """Validate file extension, emptiness, and size limit; return (safe_name, ext)."""
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower().lstrip(".")
    if ext not in settings.allowed_extension_set:
        allowed = ", ".join(sorted(settings.allowed_extension_set))
        raise ValidationError(
            f"Unsupported file type '.{ext or 'unknown'}'. Allowed types: {allowed}."
        )
    if not content or not content.strip():
        raise ValidationError("Uploaded file is empty.")
    if len(content) > settings.max_upload_size_bytes:
        raise ValidationError(
            f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB."
        )
    return safe_name, ext


def _table_to_markdown(rows: list[list[str | None]]) -> str:
    """Convert a 2D table extracted by pdfplumber/python-docx into clean Markdown."""
    cleaned_rows = [
        [clean_text(cell or "").replace("|", "/") for cell in row]
        for row in rows
        if row and any((cell or "").strip() for cell in row)
    ]
    if not cleaned_rows:
        return ""
    col_count = max(len(r) for r in cleaned_rows)
    padded = [r + [""] * (col_count - len(r)) for r in cleaned_rows]
    header = "| " + " | ".join(padded[0]) + " |"
    separator = "| " + " | ".join(["---"] * col_count) + " |"
    body = ["| " + " | ".join(r) + " |" for r in padded[1:]]
    return "\n".join([header, separator, *body])


def _extract_pdf_pages(file_path: Path) -> list[PageContent]:
    """Extract per-page text with PyMuPDF and per-page tables with pdfplumber."""
    import fitz
    import pdfplumber

    pages: list[PageContent] = []
    with fitz.open(file_path) as pdf_doc:
        page_texts = [page.get_text("text") or "" for page in pdf_doc]

    tables_by_page: dict[int, str] = {}
    try:
        with pdfplumber.open(file_path) as plumber_doc:
            for idx, page in enumerate(plumber_doc.pages, start=1):
                extracted_tables = page.extract_tables() or []
                md_tables = [_table_to_markdown(tbl) for tbl in extracted_tables]
                non_empty = [t for t in md_tables if t]
                if non_empty:
                    tables_by_page[idx] = "\n\n".join(non_empty)
    except Exception as exc:
        logger.warning("Table extraction fallback on %s: %s", file_path.name, exc)

    for idx, text in enumerate(page_texts, start=1):
        pages.append(
            PageContent(
                page_number=idx,
                text=clean_text(text),
                tables_markdown=tables_by_page.get(idx, ""),
            )
        )
    return pages


def _extract_docx_pages(file_path: Path) -> list[PageContent]:
    """Extract paragraphs and tables from a DOCX file, honoring explicit page breaks."""
    from docx import Document as DocxDocument

    doc = DocxDocument(str(file_path))
    pages_text: list[list[str]] = [[]]

    for para in doc.paragraphs:
        # Check for explicit Word page breaks inside paragraph XML
        has_break = bool(para._element.xpath(".//w:br[@w:type='page']"))
        if has_break and pages_text[-1]:
            pages_text.append([])
        text = clean_text(para.text)
        if text:
            pages_text[-1].append(text)

    table_blocks: list[str] = []
    for table in doc.tables:
        rows = [[cell.text for cell in row.cells] for row in table.rows]
        md = _table_to_markdown(rows)
        if md:
            table_blocks.append(md)

    pages: list[PageContent] = []
    for idx, lines in enumerate(pages_text, start=1):
        tables_md = "\n\n".join(table_blocks) if idx == len(pages_text) and table_blocks else ""
        pages.append(
            PageContent(
                page_number=idx,
                text="\n\n".join(lines),
                tables_markdown=tables_md,
            )
        )
    return pages


def _extract_txt_pages(file_path: Path) -> list[PageContent]:
    """Extract text from TXT files, splitting on form-feed page markers when present."""
    raw_bytes = file_path.read_bytes()
    try:
        decoded = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1", errors="replace")

    sections = decoded.split("\f") if "\f" in decoded else [decoded]
    return [
        PageContent(page_number=idx, text=clean_text(sec))
        for idx, sec in enumerate(sections, start=1)
        if clean_text(sec)
    ]


def extract_document_pages(file_path: Path, file_type: str) -> list[PageContent]:
    """Dispatch document extraction by validated file extension."""
    if file_type == "pdf":
        return _extract_pdf_pages(file_path)
    if file_type == "docx":
        return _extract_docx_pages(file_path)
    if file_type == "txt":
        return _extract_txt_pages(file_path)
    raise ValidationError(f"Unsupported document format: {file_type}")


def detect_company_and_year(
    original_filename: str,
    pages: list[PageContent],
) -> tuple[str | None, int | None]:
    """Heuristically extract company name and reporting year from filename and opening pages."""
    sample_text = "\n".join(page.text for page in pages[:3])
    detected_year: int | None = None

    # Prefer years explicitly tied to fiscal/annual report wording, then filename
    contextual_match = re.search(
        r"(?:FY|Fiscal\s+Year|Annual\s+Report|ended\s+[A-Za-z]+\s+\d{1,2},?)\s*(20[0-3][0-9])",
        sample_text,
        re.IGNORECASE,
    )
    if contextual_match:
        detected_year = int(contextual_match.group(1))
    else:
        fname_years = _YEAR_PATTERN.findall(original_filename)
        if fname_years:
            detected_year = int(fname_years[-1])
        else:
            text_years = _YEAR_PATTERN.findall(sample_text)
            if text_years:
                detected_year = int(text_years[0])

    detected_company: str | None = None
    for line in sample_text.splitlines()[:25]:
        match = _COMPANY_SUFFIX_PATTERN.match(line.strip())
        if match:
            detected_company = match.group(1).strip()
            break

    return detected_company, detected_year


def _build_extractive_summary(pages: list[PageContent], chunk_count: int) -> str:
    """Produce a factual deterministic preview summary prior to optional LLM summarization."""
    joined = " ".join(page.text for page in pages[:2]).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", joined) if len(s.strip()) > 25]
    excerpt = " ".join(sentences[:3]) if sentences else joined[:350]
    if len(excerpt) > 450:
        excerpt = excerpt[:447].rstrip() + "..."
    return (
        f"Indexed {len(pages)} page(s) into {chunk_count} searchable chunk(s). Preview: {excerpt}"
    )


def _get_or_create_company(db: Session, company_name: str) -> Company:
    """Look up a company case-insensitively or create a new Company row."""
    normalized = company_name.strip()
    existing = db.query(Company).filter(Company.name.ilike(normalized)).first()
    if existing is not None:
        return existing
    company = Company(name=normalized)
    db.add(company)
    db.flush()
    return company


def ingest_document(
    db: Session,
    filename: str,
    content: bytes,
    settings: Settings,
    company_name: str | None = None,
    reporting_year: int | None = None,
    embedding_service: EmbeddingBackend | None = None,
    vector_store: ChromaVectorStore | None = None,
) -> UploadedDocument:
    """Validate, securely store, extract, chunk, embed, and index an uploaded document."""
    safe_name, ext = validate_upload(filename, content, settings)
    settings.ensure_directories()

    stored_name = f"{uuid.uuid4().hex}_{safe_name}"
    target_path = (settings.upload_dir / stored_name).resolve()
    upload_root = settings.upload_dir.resolve()
    if not target_path.is_relative_to(upload_root):
        raise ValidationError("Invalid file storage path.")

    target_path.write_bytes(content)

    app_cfg = get_or_create_app_settings(db, settings)
    doc = UploadedDocument(
        original_filename=safe_name,
        stored_filename=stored_name,
        file_path=str(target_path),
        file_type=ext,
        file_size_bytes=len(content),
        status="processing",
    )
    db.add(doc)
    db.flush()

    try:
        pages = extract_document_pages(target_path, ext)
        non_empty_pages = [p for p in pages if p.combined_text.strip()]
        if not non_empty_pages:
            raise ValidationError(
                "No extractable text was found in this document (it may be scanned or empty)."
            )

        auto_company, auto_year = detect_company_and_year(safe_name, non_empty_pages)
        final_company_name = (
            company_name.strip() if company_name and company_name.strip() else auto_company
        )
        final_year = reporting_year if reporting_year is not None else auto_year

        if final_company_name:
            company = _get_or_create_company(db, final_company_name)
            doc.company_id = company.id
        doc.detected_company_name = final_company_name
        doc.reporting_year = final_year
        doc.page_count = len(pages)

        chunks = chunk_document_pages(
            non_empty_pages,
            chunk_size=app_cfg.chunk_size,
            chunk_overlap=app_cfg.chunk_overlap,
        )
        if not chunks:
            raise ValidationError("Document produced zero searchable chunks after cleaning.")

        embedder = embedding_service or _get_configured_embedder(app_cfg, settings)
        store = vector_store or get_vector_store(settings)
        embeddings = embedder.embed_documents([c.content for c in chunks])
        chroma_ids = store.add_chunks(
            document_id=doc.id,
            original_filename=doc.original_filename,
            company_name=doc.detected_company_name,
            reporting_year=doc.reporting_year,
            chunks=chunks,
            embeddings=embeddings,
        )

        for chunk, cid in zip(chunks, chroma_ids):
            db.add(
                DocumentChunk(
                    document_id=doc.id,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    content=chunk.content,
                    chroma_id=cid,
                    token_estimate=chunk.token_estimate,
                )
            )

        doc.chunk_count = len(chunks)
        doc.summary = _build_extractive_summary(non_empty_pages, len(chunks))
        doc.status = "processed"
        doc.error_message = None
        db.commit()
        db.refresh(doc)
        return doc

    except Exception as exc:
        logger.warning("Document processing failed for '%s': %s", safe_name, exc)
        doc.status = "failed"
        doc.error_message = (
            exc.message
            if isinstance(exc, ValidationError)
            else (
                "Failed to parse and index the uploaded document. Ensure the file is valid and unencrypted."
            )
        )
        db.commit()
        db.refresh(doc)
        return doc


def list_documents(db: Session) -> list[UploadedDocument]:
    """Return all uploaded documents ordered newest first."""
    return (
        db.query(UploadedDocument)
        .order_by(UploadedDocument.created_at.desc(), UploadedDocument.id.desc())
        .all()
    )


def get_document_or_404(db: Session, document_id: int) -> UploadedDocument:
    """Fetch an uploaded document by ID or raise NotFoundError."""
    doc = db.query(UploadedDocument).filter(UploadedDocument.id == document_id).first()
    if doc is None:
        raise NotFoundError(f"Document {document_id} was not found.")
    return doc


def search_documents(
    db: Session,
    query: str,
    settings: Settings,
    top_k: int = 5,
    document_ids: list[int] | None = None,
    embedding_service: EmbeddingBackend | None = None,
    vector_store: ChromaVectorStore | None = None,
) -> list[RetrievedChunk]:
    """Embed a query and retrieve matching chunks from ChromaDB."""
    app_cfg = get_or_create_app_settings(db, settings)
    embedder = embedding_service or _get_configured_embedder(app_cfg, settings)
    store = vector_store or get_vector_store(settings)
    ensure_document_vectors(
        db=db,
        settings=settings,
        embedder=embedder,
        store=store,
        document_ids=document_ids,
    )
    query_vec = embedder.embed_query(query)
    return store.query(query_embedding=query_vec, top_k=top_k, document_ids=document_ids)


def delete_document_safely(
    db: Session,
    document_id: int,
    settings: Settings,
    vector_store: ChromaVectorStore | None = None,
) -> None:
    """Remove a document's vectors, isolated disk file, and database records."""
    doc = get_document_or_404(db, document_id)
    store = vector_store or get_vector_store(settings)
    store.delete_document_chunks(doc.id)

    file_path = Path(doc.file_path).resolve()
    upload_root = settings.upload_dir.resolve()
    if file_path.is_relative_to(upload_root) and file_path.is_file():
        file_path.unlink()

    db.delete(doc)
    db.commit()
