"""Source-aware, prompt-injection-hardened RAG pipeline."""

from __future__ import annotations

from dataclasses import dataclass

from ai_engine.embeddings.embedding_service import EmbeddingBackend
from ai_engine.llm.base import BaseLLMProvider, LLMMessage
from ai_engine.prompts.templates import RAG_SYSTEM_PROMPT
from ai_engine.rag.vector_store import ChromaVectorStore, RetrievedChunk


@dataclass(slots=True)
class RAGResult:
    """Grounded RAG answer paired with verifiable source citations."""

    answer: str
    citations: list[dict[str, object]]
    provider_used: str
    model_used: str
    latency_ms: int
    sufficient_evidence: bool


def _format_sources_block(chunks: list[RetrievedChunk], max_chars: int = 7500) -> str:
    """Wrap retrieved chunks in explicit XML-like data tags to isolate untrusted document text."""
    parts: list[str] = []
    running_len = 0
    for idx, chunk in enumerate(chunks, start=1):
        page_str = str(chunk.page_number) if chunk.page_number is not None else "N/A"
        block = (
            f'<source index="{idx}" filename="{chunk.original_filename}" '
            f'page="{page_str}" score="{chunk.score}">\n'
            f"{chunk.content}\n"
            f"</source>"
        )
        if running_len + len(block) > max_chars and parts:
            break
        parts.append(block)
        running_len += len(block)
    return "<retrieved_sources>\n" + "\n\n".join(parts) + "\n</retrieved_sources>"


class RAGPipeline:
    """Orchestrates query embedding, vector retrieval, context construction, and cited generation."""

    def __init__(
        self,
        embedding_service: EmbeddingBackend,
        vector_store: ChromaVectorStore,
        llm_provider: BaseLLMProvider,
    ) -> None:
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.llm_provider = llm_provider

    def answer_question(
        self,
        question: str,
        top_k: int = 5,
        document_ids: list[int] | None = None,
        history: list[tuple[str, str]] | None = None,
    ) -> RAGResult:
        """Retrieve relevant document chunks and generate a grounded, cited response."""
        query_vector = self.embedding_service.embed_query(question)
        retrieved = self.vector_store.query(
            query_embedding=query_vector,
            top_k=top_k,
            document_ids=document_ids,
        )

        if not retrieved:
            return RAGResult(
                answer=(
                    "Insufficient evidence in the uploaded documents to answer this question. "
                    "No matching document chunks were found—please upload and index relevant reports first."
                ),
                citations=[],
                provider_used=self.llm_provider.provider_name,
                model_used=getattr(self.llm_provider, "model", "unknown"),
                latency_ms=0,
                sufficient_evidence=False,
            )

        sources_block = _format_sources_block(retrieved)
        messages: list[LLMMessage] = [LLMMessage(role="system", content=RAG_SYSTEM_PROMPT)]

        # Include bounded prior conversation turns for follow-up support
        if history:
            for role, content in history[-6:]:
                if role in ("user", "assistant"):
                    messages.append(LLMMessage(role=role, content=content))  # type: ignore[arg-type]

        user_prompt = (
            f"{sources_block}\n\n"
            f"User Question: {question}\n\n"
            "Remember: Cite sources as [filename, Page X] and state clearly if evidence is insufficient."
        )
        messages.append(LLMMessage(role="user", content=user_prompt))

        llm_response = self.llm_provider.generate(
            messages=messages, temperature=0.1, max_tokens=1024
        )

        citations = [
            {
                "document_id": chunk.document_id,
                "original_filename": chunk.original_filename,
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "score": chunk.score,
                "excerpt": chunk.content[:280] + ("..." if len(chunk.content) > 280 else ""),
            }
            for chunk in retrieved
        ]

        insufficient = "insufficient evidence" in llm_response.text.lower()
        return RAGResult(
            answer=llm_response.text,
            citations=citations,
            provider_used=llm_response.provider,
            model_used=llm_response.model,
            latency_ms=llm_response.latency_ms,
            sufficient_evidence=not insufficient,
        )
