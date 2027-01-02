"""Pydantic schemas for health, settings, and dashboard endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class HealthResponse(BaseModel):
    """System health and AI provider readiness summary."""

    status: Literal["ok", "degraded"]
    app_name: str
    environment: str
    database_status: Literal["connected", "error"]
    default_llm_provider: Literal["ollama", "gemini"]
    ollama_status: Literal["available", "unavailable"]
    ollama_model: str
    gemini_configured: bool
    gemini_model: str


class SettingsResponse(BaseModel):
    """Safe, non-secret runtime settings exposed to clients."""

    llm_provider: Literal["ollama", "gemini"]
    ollama_model: str
    gemini_model: str
    gemini_api_key_configured: bool
    embedding_model: str
    chunk_size: int
    chunk_overlap: int
    rag_top_k: int
    max_upload_size_mb: int
    allowed_extensions: list[str]


class SettingsUpdateRequest(BaseModel):
    """Validated payload for updating non-secret runtime settings."""

    llm_provider: Literal["ollama", "gemini"] | None = None
    ollama_model: str | None = Field(default=None, min_length=1, max_length=100)
    gemini_model: str | None = Field(default=None, min_length=1, max_length=100)
    chunk_size: int | None = Field(default=None, ge=200, le=4000)
    chunk_overlap: int | None = Field(default=None, ge=0, le=1000)
    rag_top_k: int | None = Field(default=None, ge=1, le=20)

    @model_validator(mode="after")
    def validate_chunk_relationship(self) -> "SettingsUpdateRequest":
        """Ensure chunk_overlap stays smaller than chunk_size when both are supplied."""
        if (
            self.chunk_size is not None
            and self.chunk_overlap is not None
            and self.chunk_overlap >= self.chunk_size
        ):
            raise ValueError("chunk_overlap must be strictly smaller than chunk_size.")
        return self


class RecentDocumentItem(BaseModel):
    """Lightweight document summary shown on the dashboard."""

    id: int
    original_filename: str
    status: str
    detected_company_name: str | None = None
    reporting_year: int | None = None
    created_at: datetime


class RecentSessionItem(BaseModel):
    """Lightweight research session summary shown on the dashboard."""

    id: int
    title: str
    active_provider: str | None = None
    created_at: datetime


class RecentReportItem(BaseModel):
    """Lightweight report summary shown on the dashboard."""

    id: int
    title: str
    created_at: datetime


class DashboardSummaryResponse(BaseModel):
    """Aggregated real statistics from the FinResearch AI database."""

    total_documents: int
    processed_documents: int
    failed_documents: int
    total_sessions: int
    total_reports: int
    total_companies: int
    total_news_articles: int
    total_risk_assessments: int
    document_status_breakdown: dict[str, int]
    recent_documents: list[RecentDocumentItem]
    recent_sessions: list[RecentSessionItem]
    recent_reports: list[RecentReportItem]
