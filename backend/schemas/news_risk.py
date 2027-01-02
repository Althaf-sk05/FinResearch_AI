"""Pydantic schemas for Financial News Research and Risk Analysis."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class NewsFetchRequest(BaseModel):
    """Fetch public RSS financial news by company or topic."""

    query: str = Field(..., min_length=1, max_length=200)
    company_id: int | None = None
    custom_rss_url: str | None = Field(default=None, max_length=500)
    max_articles: int = Field(default=10, ge=1, le=30)


class NewsArticleResponse(BaseModel):
    """Stored financial news item with verified source metadata."""

    id: int
    company_id: int | None = None
    title: str
    source_name: str
    article_url: str
    published_at: datetime | None = None
    event_date_note: str | None = None
    raw_snippet: str | None = None
    ai_summary: str | None = None
    topic_query: str | None = None
    created_at: datetime


class NewsSummarizeRequest(BaseModel):
    """Optional provider override for summarizing a fetched news article."""

    provider: Literal["ollama", "gemini"] | None = None


class RiskAnalyzeRequest(BaseModel):
    """Trigger evidence-backed risk analysis for a company/documents/news."""

    company_id: int | None = None
    document_ids: list[int] | None = None
    include_news: bool = True
    use_llm: bool = False
    provider: Literal["ollama", "gemini"] | None = None


class RiskAssessmentResponse(BaseModel):
    """Structured risk finding with evidence, source, metric, severity, and uncertainty."""

    id: int
    company_id: int | None = None
    source_document_id: int | None = None
    source_article_id: int | None = None
    category: str
    severity: Literal["low", "medium", "high", "critical"]
    description: str
    supporting_evidence: str
    source_reference: str
    relevant_metric: str | None = None
    uncertainty_note: str
    created_at: datetime


class NewsFilterParams(BaseModel):
    """Optional filter parameters for querying saved news articles."""

    query: str | None = None
    company_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None
