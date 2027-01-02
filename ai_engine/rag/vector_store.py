"""Persistent ChromaDB vector store wrapper with source-aware retrieval."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chromadb

from ai_engine.rag.chunker import DocumentChunkData


@dataclass(slots=True)
class RetrievedChunk:
    """Retrieved document passage with provenance metadata and similarity score."""

    chroma_id: str
    document_id: int
    original_filename: str
    page_number: int | None
    chunk_index: int
    company_name: str | None
    reporting_year: int | None
    content: str
    score: float


class ChromaVectorStore:
    """Manages document chunk embeddings inside a persistent ChromaDB collection."""

    def __init__(
        self,
        persist_directory: Path | str,
        collection_name: str = "finresearch_documents",
    ) -> None:
        self.persist_directory = Path(persist_directory)
        self.persist_directory.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name
        self._client = chromadb.PersistentClient(path=str(self.persist_directory))
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def add_chunks(
        self,
        document_id: int,
        original_filename: str,
        company_name: str | None,
        reporting_year: int | None,
        chunks: list[DocumentChunkData],
        embeddings: list[list[float]],
    ) -> list[str]:
        """Store chunk texts, metadata, and precomputed embeddings in ChromaDB."""
        if not chunks:
            return []
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings must have identical lengths.")

        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, Any]] = []

        for chunk in chunks:
            chroma_id = f"doc_{document_id}_chunk_{chunk.chunk_index}"
            ids.append(chroma_id)
            documents.append(chunk.content)
            meta: dict[str, Any] = {
                "document_id": int(document_id),
                "original_filename": original_filename,
                "page_number": int(chunk.page_number),
                "chunk_index": int(chunk.chunk_index),
            }
            if company_name:
                meta["company_name"] = company_name
            if reporting_year is not None:
                meta["reporting_year"] = int(reporting_year)
            metadatas.append(meta)

        self._collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        return ids

    def query(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        document_ids: list[int] | None = None,
    ) -> list[RetrievedChunk]:
        """Retrieve top-k relevant chunks optionally filtered to selected documents."""
        total = self._collection.count()
        if total == 0:
            return []

        where_filter: dict[str, Any] | None = None
        if document_ids:
            if len(document_ids) == 1:
                where_filter = {"document_id": int(document_ids[0])}
            else:
                where_filter = {"document_id": {"$in": [int(d) for d in document_ids]}}

        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, total),
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        ids_list = results.get("ids", [[]])[0]
        docs_list = results.get("documents", [[]])[0]
        metas_list = results.get("metadatas", [[]])[0]
        dists_list = results.get("distances", [[]])[0]

        retrieved: list[RetrievedChunk] = []
        for cid, content, meta, distance in zip(ids_list, docs_list, metas_list, dists_list):
            meta = meta or {}
            # Cosine distance in Chroma is in [0, 2]; convert to similarity score in [0, 1]
            similarity = max(0.0, min(1.0, 1.0 - float(distance)))
            retrieved.append(
                RetrievedChunk(
                    chroma_id=cid,
                    document_id=int(meta.get("document_id", 0)),
                    original_filename=str(meta.get("original_filename", "unknown")),
                    page_number=meta.get("page_number"),
                    chunk_index=int(meta.get("chunk_index", 0)),
                    company_name=meta.get("company_name"),
                    reporting_year=meta.get("reporting_year"),
                    content=content,
                    score=round(similarity, 4),
                )
            )
        return retrieved

    def delete_document_chunks(self, document_id: int) -> None:
        """Delete all vectors belonging to a document ID."""
        self._collection.delete(where={"document_id": int(document_id)})

    def document_count(self, document_id: int) -> int:
        """Return the number of vectors currently stored for one document."""
        result = self._collection.get(
            where={"document_id": int(document_id)},
            include=[],
        )
        return len(result.get("ids", []))

    def count(self) -> int:
        """Return the number of vectors currently stored."""
        return int(self._collection.count())
