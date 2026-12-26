"""Local sentence-transformer embedding service with lazy model loading."""

from __future__ import annotations

import logging
from typing import Protocol

logger = logging.getLogger(__name__)


class EmbeddingBackend(Protocol):
    """Protocol allowing lightweight test doubles alongside SentenceTransformer."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of document texts into float vectors."""

    def embed_query(self, text: str) -> list[float]:
        """Embed a single search query into a float vector."""


class SentenceTransformerEmbeddingService:
    """Wrapper around SentenceTransformer (default: all-MiniLM-L6-v2)."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self._model = None

    def _load_model(self):
        if self._model is None:
            logger.info("Loading embedding model '%s'...", self.model_name)
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name, device="cpu")
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate normalized float embeddings for a list of text chunks."""
        if not texts:
            return []
        model = self._load_model()
        vectors = model.encode(
            texts,
            batch_size=16,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        return [vec.tolist() for vec in vectors]

    def embed_query(self, text: str) -> list[float]:
        """Generate a normalized float embedding for a single user query."""
        mod  el = self._load_model()
        vector = model.encode(
            [text],
            show_progress_bar=False,
            normalize_embeddings=True,
        )[0]
        return vector.tolist()
