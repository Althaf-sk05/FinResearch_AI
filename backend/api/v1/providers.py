"""LLM provider status endpoints."""

from fastapi import APIRouter, Depends

from ai_engine.llm.manager import LLMProviderManager
from backend.api.deps import get_llm_manager_dep
from backend.schemas.chat import ProviderInfo, ProvidersStatusResponse

router = APIRouter(prefix="/providers", tags=["LLM Providers"])


@router.get("/status", response_model=ProvidersStatusResponse)
def get_providers_status(
    llm_manager: LLMProviderManager = Depends(get_llm_manager_dep),
) -> ProvidersStatusResponse:
    """Report availability of local Ollama and optional cloud Gemini models."""
    statuses = llm_manager.get_all_statuses()
    return ProvidersStatusResponse(
        active_provider=str(statuses["active_provider"]),
        ollama=ProviderInfo(**statuses["ollama"]),
        gemini=ProviderInfo(**statuses["gemini"]),
    )
