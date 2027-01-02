"""Company entity model."""

from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.base import Base, TimestampMixin


class Company(TimestampMixin, Base):
    """Normalized company profile linked to documents, metrics, risks, and reports."""

    __tablename__ = "companies"
    __table_args__ = (Index("ix_companies_name_lower", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    ticker: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    sector: Mapped[str | None] = mapped_column(String(120), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    documents = relationship("UploadedDocument", back_populates="company")
    financial_metrics = relationship("FinancialMetric", back_populates="company")
    risk_assessments = relationship("RiskAssessment", back_populates="company")
    research_reports = relationship("ResearchReport", back_populates="company")
