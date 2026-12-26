"""Integration tests for Research Chat RAG Q&A, history, summarization, and provider status."""

from fastapi.testclient import TestClient

from ai_engine.llm.base import BaseLLMProvider, LLMMessage, LLMResponse
from ai_engine.llm.manager import LLMProviderManager
from ai_engine.rag.vector_store import ChromaVectorStore
from backend.api.deps import get_embedder_dep, get_llm_manager_dep, get_vector_store_dep
from backend.core.config import Settings, get_settings
from backend.db.session import get_db
from backend.main import create_app
from tests.integration.test_documents_api import DeterministicTestEmbedder


class FakeLLMProvider(BaseLLMProvider):
    """Deterministic LLM double verifying RAG prompts, follow-up history, and summaries."""

    provider_name = "ollama"
    model = "llama3.2:3b"

    def is_available(self) -> tuple[bool, str]:
        return True, "Fake Ollama ready"

    def generate(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.1,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        last_user = messages[-1].content
        if "<document_excerpts>" in last_user:
            return LLMResponse(
                text="Summary: Synthetic Polaris Inc reported FY2025 revenue of 900M USD.",
                provider="ollama",
                model=self.model,
                latency_ms=15,
            )
        if "Follow-up" in last_user:
            # Verify prior conversation history was passed
            assert any("revenue" in m.content.lower() for m in messages[:-1])
            return LLMResponse(
                text="Operating cash flow was 180M USD [polaris_2025.txt, Page 2].",
                provider="ollama",
                model=self.model,
                latency_ms=18,
            )
        return LLMResponse(
            text="Synthetic Polaris Inc generated 900M USD revenue [polaris_2025.txt, Page 1].",
            provider="ollama",
            model=self.model,
            latency_ms=20,
        )


class FakeLLMManager(LLMProviderManager):
    """Provider manager returning FakeLLMProvider without network calls."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self._fake = FakeLLMProvider()

    def get_provider(self, provider_name: str | None = None, model_override: str | None = None):
        return self._fake

    def get_all_statuses(self) -> dict[str, dict[str, object]]:
        return {
            "active_provider": "ollama",
            "ollama": {"available": True, "model": "llama3.2:3b", "message": "Ready"},
            "gemini": {"available": True, "model": "gemini-2.5-flash", "message": "Configured"},
        }


def test_rag_chat_followup_citations_and_summarization(
    db_session,
    test_settings: Settings,
) -> None:
    """Verify document indexing, AI summarization, cited Q&A, follow-up history, and providers."""
    app = create_app()
    embedder = DeterministicTestEmbedder()
    vector_store = ChromaVectorStore(
        persist_directory=test_settings.vectorstore_dir,
        collection_name="test_chat_rag_docs",
    )
    llm_manager = FakeLLMManager(test_settings)

    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_embedder_dep] = lambda: embedder
    app.dependency_overrides[get_vector_store_dep] = lambda: vector_store
    app.dependency_overrides[get_llm_manager_dep] = lambda: llm_manager

    with TestClient(app) as client:
        # 1. Check providers status endpoint
        prov_res = client.get("/api/v1/providers/status")
        assert prov_res.status_code == 200
        assert prov_res.json()["ollama"]["available"] is True

        # 2. Upload multi-page synthetic TXT report
        report_text = (
            b"Synthetic Polaris Inc Annual Report FY 2025.\n"
            b"Total revenue was 900M USD in FY2025.\f"
            b"Cash Flow Statement: Operating cash flow reached 180M USD."
        )
        up_res = client.post(
            "/api/v1/documents/upload",
            files={"file": ("polaris_2025.txt", report_text, "text/plain")},
        )
        assert up_res.status_code == 201
        doc_id = up_res.json()["id"]

        # 3. AI Summarize endpoint updates stored summary
        sum_res = client.post(f"/api/v1/documents/{doc_id}/summarize")
        assert sum_res.status_code == 200
        assert "900M USD" in sum_res.json()["summary"]

        # 4. Ask initial RAG question (auto-creates session)
        ask1 = client.post(
            "/api/v1/chat/ask",
            json={"question": "What was Polaris revenue in FY2025?", "document_ids": [doc_id]},
        )
        assert ask1.status_code == 200
        ans1 = ask1.json()
        assert ans1["sufficient_evidence"] is True
        assert ans1["citations"][0]["original_filename"] == "polaris_2025.txt"
        session_id = ans1["session_id"]

        # 5. Ask follow-up in the same session
        ask2 = client.post(
            "/api/v1/chat/ask",
            json={
                "question": "Follow-up: What was operating cash flow?",
                "session_id": session_id,
                "document_ids": [doc_id],
            },
        )
        assert ask2.status_code == 200
        assert "180M USD" in ask2.json()["answer"]

        # 6. Verify persisted session history has 4 messages (2 user + 2 assistant)
        sess_res = client.get(f"/api/v1/chat/sessions/{session_id}")
        assert sess_res.status_code == 200
        assert len(sess_res.json()["messages"]) == 4
