"""Financial metrics, news articles, risk assessments, and research reports."""

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.base import Base, TimestampMixin


class FinancialMetric(TimestampMixin, Base):
    """Reported or calculated financial metric tied to a company and period."""

    __tablename__ = "financial_metrics"
    __table_args__ = (
        Index("ix_financial_metrics_company_period", "company_id", "period_label"),
        Index("ix_financial_metrics_name", "metric_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("uploaded_documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    statement_type: Mapped[str] = mapped_column(String(40), nullable=False)
    metric_name: Mapped[str] = mapped_column(String(120), nullable=False)
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(40), default="USD", nullable=False)
    period_label: Mapped[str] = mapped_column(String(40), nullable=False)
    fiscal_year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    is_calculated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    formula_note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    company = relationship("Company", back_populates="financial_metrics")


class NewsArticle(TimestampMixin, Base):
    """Verified public RSS/API financial news item with explicit dates and source URL."""

    __tablename__ = "news_articles"
    __table_args__ = (Index("ix_news_articles_published_at", "published_at"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    article_url: Mapped[str] = mapped_column(String(1000), nullable=False, unique=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    event_date_note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    raw_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic_query: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)


class RiskAssessment(TimestampMixin, Base):
    """Evidence-backed financial, operational, market, or regulatory risk finding."""

    __tablename__ = "risk_assessments"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="ck_risk_valid_severity",
        ),
        Index("ix_risk_assessments_category_severity", "category", "severity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("uploaded_documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_article_id: Mapped[int | None] = mapped_column(
        ForeignKey("news_articles.id", ondelete="SET NULL"),
        nullable=True,
    )
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence: Mapped[str] = mapped_column(Text, nullable=False)
    source_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    relevant_metric: Mapped[str | None] = mapped_column(String(200), nullable=True)
    uncertainty_note: Mapped[str] = mapped_column(Text, nullable=False)

    company = relationship("Company", back_populates="risk_assessments")


class ResearchReport(TimestampMixin, Base):
    """Generated structured financial research report and export paths."""

    __tablename__ = "research_reports"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    sections: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    markdown_content: Mapped[str] = mapped_column(Text, nullable=False)
    sources_used: Mapped[list | None] = mapped_column(JSON, nullable=True)
    markdown_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    docx_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)

    company = relationship("Company", back_populates="research_reports")
