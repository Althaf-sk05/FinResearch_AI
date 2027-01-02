"""Embedding backends for local development and Gemini cloud deployments."""

from __future__ import annotations

import logging
from typing import Protocol

logger = logging.getLogger(__name__)


class EmbeddingBackend(Protocol):
    """Protocol shared by local and cloud embedding providers."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of document texts into float vectors."""

    def embed_query(self, text: str) -> list[float]:
        """Embed a single search query into a float vector."""


class SentenceTransformerEmbeddingService:
    """CPU-only local embedding service (default: all-MiniLM-L6-v2)."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self._model = None

    def _load_model(self):
        if self._model is None:
            logger.info("Loading local embedding model '%s'...", self.model_name)
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name, device="cpu")
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._load_model().encode(
            texts, batch_size=16, show_progress_bar=False, normalize_embeddings=True
        )
        return [vec.tolist() for vec in vectors]

    def embed_query(self, text: str) -> list[float]:
        vector = self._load_model().encode(
            [text], show_progress_bar=False, normalize_embeddings=True
        )[0]
        return vector.tolist()


class GeminiEmbeddingService:
    """Google Gemini embeddings for cloud deployments without local model weights."""

    def __init__(
        self,
        api_key: str | None,
        model_name: str = "gemini-embedding-001",
        output_dimensionality: int = 768,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.model_name = model_name
        self.output_dimensionality = output_dimensionality
        self._client = None

    def _get_client(self):
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is required for Gemini embeddings.")
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def _embed(self, contents: list[str], task_type: str) -> list[list[float]]:
        if not contents:
            return []
        from google.genai import types

        response = self._get_client().models.embed_content(
            model=self.model_name,
            contents=contents,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=self.output_dimensionality,
            ),
        )
        embeddings = getattr(response, "embeddings", None) or []
        if len(embeddings) != len(contents):
            raise RuntimeError("Gemini returned an unexpected number of embeddings.")
        return [list(item.values) for item in embeddings]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed document passages using Gemini's retrieval-document task."""
        return self._embed(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        """Embed search questions using Gemini's retrieval-query task."""
        vectors = self._embed([text], "RETRIEVAL_QUERY")
        return vectors[0]
