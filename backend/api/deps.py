"""Shared FastAPI dependencies for embeddings, vector store, and LLM providers."""

from fastapi import Depends
from sqlalchemy.orm import Session

from ai_engine.embeddings.embedding_service import EmbeddingBackend
from ai_engine.llm.manager import LLMProviderManager
from ai_engine.rag.vector_store import ChromaVectorStore
from backend.core.config import Settings, get_settings
from backend.db.session import get_db
from backend.services.chat_service import build_llm_manager
from backend.services.document_service import _get_configured_embedder, get_vector_store
from backend.services.settings_service import get_or_create_app_settings


def get_embedder_dep(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EmbeddingBackend:
    """Return the configured local or Gemini embedding service."""
    app_cfg = get_or_create_app_settings(db, settings)
    return _get_configured_embedder(app_cfg, settings)


def get_vector_store_dep(settings: Settings = Depends(get_settings)) -> ChromaVectorStore:
    """Return the persistent ChromaVectorStore instance."""
    return get_vector_store(settings)


def get_llm_manager_dep(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LLMProviderManager:
    """Return the configured LLMProviderManager."""
    return build_llm_manager(db, settings)
