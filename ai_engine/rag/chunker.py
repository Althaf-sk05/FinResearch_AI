"""Text cleaning and page-preserving document chunking utilities."""

from __future__ import annotations

import re
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter


@dataclass(slots=True)
class PageContent:
    """Extracted text and optional Markdown tables for a single document page."""

    page_number: int
    text: str
    tables_markdown: str = ""

    @property
    def combined_text(self) -> str:
        """Combine body text and extracted table markdown cleanly."""
        parts = [self.text.strip()] if self.text.strip() else []
        if self.tables_markdown.strip():
            parts.append(self.tables_markdown.strip())
        return "\n\n".join(parts)


@dataclass(slots=True)
class DocumentChunkData:
    """Single chunk preserving original page provenance."""

    chunk_index: int
    page_number: int
    content: str
    token_estimate: int


def clean_text(raw_text: str) -> str:
    """Normalize control characters and excessive whitespace while keeping paragraphs."""
    if not raw_text:
        return ""
    # Remove null bytes and non-printable control chars except newlines and tabs
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", raw_text)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse runs of spaces/tabs on a line, and reduce 3+ newlines to 2
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return "\n".join(line.strip() for line in cleaned.splitlines()).strip()


def estimate_tokens(text: str) -> int:
    """Approximate token count (~4 characters per token for English text)."""
    if not text:
        return 0
    return max(1, len(text) // 4)


def chunk_document_pages(
    pages: list[PageContent],
    chunk_size: int = 900,
    chunk_overlap: int = 150,
) -> list[DocumentChunkData]:
    """Split each page into overlapping chunks while preserving page_number metadata."""
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size.")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: list[DocumentChunkData] = []
    chunk_idx = 0

    for page in pages:
        cleaned = clean_text(page.combined_text)
        if not cleaned:
            continue
        for piece in splitter.split_text(cleaned):
            piece_clean = piece.strip()
            if not piece_clean:
                continue
            chunks.append(
                DocumentChunkData(
                    chunk_index=chunk_idx,
                    page_number=page.page_number,
                    content=piece_clean,
                    token_estimate=estimate_tokens(piece_clean),
                )
            )
            chunk_idx += 1

    return chunks
