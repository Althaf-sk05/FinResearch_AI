"""Integration tests for PDF/DOCX/TXT ingestion, table extraction, search, and deletion."""

import hashlib
import io
from pathlib import Path

from fastapi.testclient import TestClient

from ai_engine.rag.vector_store import ChromaVectorStore
from backend.api.deps import get_embedder_dep, get_vector_store_dep
from backend.core.config import Settings, get_settings
from backend.db.session import get_db
from backend.main import create_app


class DeterministicTestEmbedder:
    """Fast deterministic 64-dim keyword/hash embedder for integration tests."""

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * 64
        for token in text.lower().split():
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = digest[0] % 64
            vec[idx] += 1.0
        norm = sum(v * v for v in vec) ** 0.5
        return [v / norm for v in vec] if norm > 0 else vec

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def _build_synthetic_pdf_bytes() -> bytes:
    """Create a real 2-page synthetic PDF with text and a table using PyMuPDF."""
    import fitz

    doc = fitz.open()
    page1 = doc.new_page()
    page1.insert_text(
        (50, 72),
        "Synthetic Nova Corp\nAnnual Report FY 2025\n"
        "Page 1 Executive Overview: Synthetic revenue reached 1200 million USD.",
    )
    page2 = doc.new_page()
    page2.insert_text(
        (50, 72),
        "Page 2 Liquidity and Debt Notes: Cash reserves totaled 340 million USD.",
    )
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _build_synthetic_docx_bytes() -> bytes:
    """Create a real synthetic DOCX with paragraphs and a financial table."""
    from docx import Document as DocxDocument

    doc = DocxDocument()
    doc.add_heading("Synthetic Orion Ltd", level=1)
    doc.add_paragraph("Annual Report FY 2024. Operating cash flow remained positive.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Metric"
    table.cell(0, 1).text = "FY2024"
    table.cell(1, 0).text = "Revenue"
    table.cell(1, 1).text = "850M"

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_pdf_docx_txt_upload_search_and_delete_flow(
    db_session,
    test_settings: Settings,
) -> None:
    """End-to-end test of upload, page extraction, Chroma search, and clean deletion."""
    app = create_app()
    embedder = DeterministicTestEmbedder()
    vector_store = ChromaVectorStore(
        persist_directory=test_settings.vectorstore_dir,
        collection_name="test_finresearch_docs",
    )

    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_embedder_dep] = lambda: embedder
    app.dependency_overrides[get_vector_store_dep] = lambda: vector_store

    with TestClient(app) as client:
        # 1. Upload synthetic PDF
        pdf_res = client.post(
            "/api/v1/documents/upload",
            files={"file": ("nova_2025.pdf", _build_synthetic_pdf_bytes(), "application/pdf")},
        )
        assert pdf_res.status_code == 201
        pdf_doc = pdf_res.json()
        assert pdf_doc["status"] == "processed"
        assert pdf_doc["page_count"] == 2
        assert pdf_doc["detected_company_name"] == "Synthetic Nova Corp"
        assert pdf_doc["reporting_year"] == 2025
        assert pdf_doc["chunk_count"] >= 2

        # 2. Upload synthetic DOCX
        docx_res = client.post(
            "/api/v1/documents/upload",
            files={
                "file": (
                    "orion_2024.docx",
                    _build_synthetic_docx_bytes(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert docx_res.status_code == 201
        docx_doc = docx_res.json()
        assert docx_doc["status"] == "processed"
        assert docx_doc["detected_company_name"] == "Synthetic Orion Ltd"

        # 3. Verify DOCX detail contains extracted table markdown
        detail_res = client.get(f"/api/v1/documents/{docx_doc['id']}")
        assert detail_res.status_code == 200
        joined_chunks = "\n".join(c["content"] for c in detail_res.json()["chunks"])
        assert "Revenue" in joined_chunks and "850M" in joined_chunks

        # 4. Upload TXT with form-feed page separator
        txt_bytes = b"Synthetic TXT Page 1.\fSynthetic TXT Page 2 risk note."
        txt_res = client.post(
            "/api/v1/documents/upload",
            files={"file": ("notes_2025.txt", txt_bytes, "text/plain")},
            data={"company_name": "Synthetic Vega Inc", "reporting_year": "2025"},
        )
        assert txt_res.status_code == 201
        assert txt_res.json()["page_count"] == 2

        # 5. Semantic search retrieves PDF page 2 for cash reserves
        search_res = client.post(
            "/api/v1/documents/search",
            json={"query": "Cash reserves totaled 340 million USD", "top_k": 3},
        )
        assert search_res.status_code == 200
        hits = search_res.json()["hits"]
        assert len(hits) >= 1
        assert any(
            h["original_filename"] == "nova_2025.pdf" and h["page_number"] == 2 for h in hits
        )

        # 6. Corrupted PDF records failed status cleanly without crashing
        corrupt_res = client.post(
            "/api/v1/documents/upload",
            files={"file": ("broken.pdf", b"not-a-valid-pdf-stream", "application/pdf")},
        )
        assert corrupt_res.status_code == 201
        assert corrupt_res.json()["status"] == "failed"
        assert corrupt_res.json()["error_message"]

        # 7. Disallowed extension rejected with 422
        bad_ext = client.post(
            "/api/v1/documents/upload",
            files={"file": ("script.bat", b"echo hi", "text/plain")},
        )
        assert bad_ext.status_code == 422

        # 8. Safe deletion cleans disk, SQLite, and ChromaDB
        count_before = vector_store.count()
        del_res = client.delete(f"/api/v1/documents/{pdf_doc['id']}")
        assert del_res.status_code == 204
        assert vector_store.count() < count_before
        assert len(list(Path(test_settings.upload_dir).glob("*nova_2025.pdf"))) == 0
        assert client.get(f"/api/v1/documents/{pdf_doc['id']}").status_code == 404
