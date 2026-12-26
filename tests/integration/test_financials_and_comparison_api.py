"""Integration tests for Financial Analysis and Company Comparison APIs."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from ai_engine.llm.base import BaseLLMProvider, LLMMessage, LLMResponse
from ai_engine.llm.manager import LLMProviderManager
from backend.api.deps import get_llm_manager_dep
from backend.core.config import Settings, get_settings
from backend.db.session import get_db
from backend.main import create_app

SYNTHETIC_DATASET = (
    Path(__file__).resolve().parents[2] / "data" / "sample_synthetic" / "synthetic_financials.json"
)


class ComparisonFakeLLM(BaseLLMProvider):
    provider_name = "ollama"
    model = "llama3.2:3b"

    def is_available(self) -> tuple[bool, str]:
        return True, "Ready"

    def generate(
        self, messages: list[LLMMessage], temperature: float = 0.1, max_tokens: int = 1024
    ):
        return LLMResponse(
            text="Synthetic Apex Corp (FY2025) outperformed Synthetic Beacon Ltd (FY2024) on margin; note period mismatch.",
            provider="ollama",
            model=self.model,
            latency_ms=10,
        )


class ComparisonFakeManager(LLMProviderManager):
    def get_provider(self, provider_name: str | None = None, model_override: str | None = None):
        return ComparisonFakeLLM()


def test_financial_analysis_and_company_comparison_with_period_mismatch(
    db_session,
    test_settings: Settings,
) -> None:
    """Verify persistence of reported vs calculated metrics and period-mismatch comparison warnings."""
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_llm_manager_dep] = lambda: ComparisonFakeManager(test_settings)

    dataset = json.loads(SYNTHETIC_DATASET.read_text(encoding="utf-8"))

    with TestClient(app) as client:
        res_a = client.post("/api/v1/financials/analyze", json=dataset["companies"][0])
        res_b = client.post("/api/v1/financials/analyze", json=dataset["companies"][1])
        assert res_a.status_code == 201
        assert res_b.status_code == 201

        a_data = res_a.json()
        b_data = res_b.json()
        assert all(m["is_calculated"] is False for m in a_data["reported_metrics"])
        assert all(m["is_calculated"] is True for m in a_data["calculated_ratios"])

        # Verify retrieval endpoint
        get_a = client.get(
            f"/api/v1/financials/companies/{a_data['company_id']}?period_label=FY2025"
        )
        assert get_a.status_code == 200
        assert len(get_a.json()["calculated_ratios"]) == 5

        # Compare FY2025 vs FY2024 -> period_mismatch_detected must be True
        comp_res = client.post(
            "/api/v1/comparisons",
            json={
                "targets": [
                    {"company_id": a_data["company_id"], "period_label": "FY2025"},
                    {"company_id": b_data["company_id"], "period_label": "FY2024"},
                ],
                "include_llm_explanation": True,
            },
        )
        assert comp_res.status_code == 200
        comp = comp_res.json()
        assert comp["period_mismatch_detected"] is True
        assert any("Incompatible reporting periods" in lim for lim in comp["limitations"])
        assert comp["llm_explanation"] is not None
        assert len(comp["snapshots"]) == 2
