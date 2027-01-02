"""Uploaded document and document chunk ORM models."""

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.base import Base, TimestampMixin


class UploadedDocument(TimestampMixin, Base):
    """Metadata and processing lifecycle for an uploaded financial document."""

    __tablename__ = "uploaded_documents"
    __table_args__ = (
        CheckConstraint("file_size_bytes >= 0", name="ck_doc_size_non_negative"),
        CheckConstraint("page_count >= 0", name="ck_doc_pages_non_negative"),
        CheckConstraint(
            "status IN ('pending', 'processing', 'processed', 'failed')",
            name="ck_doc_valid_status",
        ),
        Index("ix_uploaded_documents_status", "status"),
        Index("ix_uploaded_documents_reporting_year", "reporting_year"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str] = mapped_column(String(20), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    detected_company_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reporting_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    company = relationship("Company", back_populates="documents")
    chunks = relationship(
        "DocumentChunk",
        back_populates="document",
        cascade="all, delete-orphan",
    )


class DocumentChunk(TimestampMixin, Base):
    """Searchable text chunk mapped back to a source document and Chroma vector ID."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        CheckConstraint("chunk_index >= 0", name="ck_chunk_index_non_negative"),
        Index("ix_document_chunks_doc_idx", "document_id", "chunk_index"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("uploaded_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    chroma_id: Mapped[str | None] = mapped_column(String(120), nullable=True, unique=True)
    token_estimate: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    document = relationship("UploadedDocument", back_populates="chunks")
