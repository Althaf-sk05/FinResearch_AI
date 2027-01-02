"""Re-export all ORM models so SQLAlchemy and Alembic discover every table."""

from backend.models.analysis import (
    FinancialMetric,
    NewsArticle,
    ResearchReport,
    RiskAssessment,
)
from backend.models.company import Company
from backend.models.document import DocumentChunk, UploadedDocument
from backend.models.research import ChatMessage, ResearchSession
from backend.models.settings import ApplicationSettings

__all__ = [
    "ApplicationSettings",
    "ChatMessage",
    "Company",
    "DocumentChunk",
    "FinancialMetric",
    "NewsArticle",
    "ResearchReport",
    "ResearchSession",
    "RiskAssessment",
    "UploadedDocument",
]
