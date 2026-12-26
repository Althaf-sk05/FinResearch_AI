"""Health check endpoint reporting database and AI provider readiness."""

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.core.config import Settings, get_settings
from backend.db.session import get_db
from backend.schemas.common import HealthResponse

router = APIRouter(tags=["Health"])


def _check_ollama_reachable(base_url: str) -> str:
    """Check quickly whether a local Ollama server responds without raising."""
    try:
        response = httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=1.5)
        return "available" if response.status_code == 200 else "unavailable"
    except httpx.HTTPError:
        return "unavailable"


@router.get("/health", response_model=HealthResponse)
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Verify database connectivity and inspect local/cloud LLM readiness."""
    db_status = "connected"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    ollama_status = _check_ollama_reachable(settings.ollama_base_url)
    overall_status = "ok" if db_status == "connected" else "degraded"

    return HealthResponse(
        status=overall_status,  # type: ignore[arg-type]
        app_name=settings.app_name,
        environment=settings.app_env,
        database_status=db_status,  # type: ignore[arg-type]
        default_llm_provider=settings.default_llm_provider,
        ollama_status=ollama_status,  # type: ignore[arg-type]
        ollama_model=settings.ollama_model,
        gemini_configured=settings.is_gemini_configured,
        gemini_model=settings.gemini_model,
    )
