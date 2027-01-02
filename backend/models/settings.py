"""Persisted non-secret application settings ORM model."""

from sqlalchemy import CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.db.base import Base, TimestampMixin


class ApplicationSettings(TimestampMixin, Base):
    """Runtime-configurable non-secret AI and RAG preferences."""

    __tablename__ = "application_settings"
    __table_args__ = (
        CheckConstraint(
            "llm_provider IN ('ollama', 'gemini')",
            name="ck_settings_valid_provider",
        ),
        CheckConstraint("chunk_size >= 200 AND chunk_size <= 4000", name="ck_settings_chunk_size"),
        CheckConstraint("rag_top_k >= 1 AND rag_top_k <= 20", name="ck_settings_rag_top_k"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    llm_provider: Mapped[str] = mapped_column(String(40), default="ollama", nullable=False)
    ollama_model: Mapped[str] = mapped_column(String(100), default="llama3.2:3b", nullable=False)
    gemini_model: Mapped[str] = mapped_column(
        String(100), default="gemini-2.5-flash", nullable=False
    )
    embedding_model: Mapped[str] = mapped_column(
        String(120), default="all-MiniLM-L6-v2", nullable=False
    )
    chunk_size: Mapped[int] = mapped_column(Integer, default=900, nullable=False)
    chunk_overlap: Mapped[int] = mapped_column(Integer, default=150, nullable=False)
    rag_top_k: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
