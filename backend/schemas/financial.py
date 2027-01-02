"""Pydantic schemas for Financial Statement Analysis and Company Comparison."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class FinancialStatementInput(BaseModel):
    """Reported financial statement inputs for a company and reporting period."""

    company_name: str = Field(..., min_length=1, max_length=200)
    ticker: str | None = Field(default=None, max_length=20)
    period_label: str = Field(..., min_length=2, max_length=40, examples=["FY2025"])
    fiscal_year: int | None = Field(default=None, ge=1900, le=2100)
    unit: str = Field(default="USD Millions", min_length=1, max_length=40)
    source_document_id: int | None = None

    # Income Statement
    revenue: float | None = Field(default=None, ge=0)
    previous_revenue: float | None = Field(default=None, ge=0)
    net_profit: float | None = None

    # Balance Sheet
    current_assets: float | None = Field(default=None, ge=0)
    current_liabilities: float | None = Field(default=None, ge=0)
    total_assets: float | None = Field(default=None, ge=0)
    total_liabilities: float | None = Field(default=None, ge=0)
    total_debt: float | None = Field(default=None, ge=0)
    shareholders_equity: float | None = None

    # Cash Flow Statement
    operating_cash_flow: float | None = None
    capital_expenditures: float | None = Field(default=None, ge=0)

    @field_validator("company_name", "period_label", "unit")
    @classmethod
    def strip_text(cls, value: str) -> str:
        """Trim leading/trailing whitespace from required labels."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class MetricItem(BaseModel):
    """Single reported or calculated financial metric with clear provenance."""

    id: int | None = None
    statement_type: str
    metric_name: str
    display_name: str
    metric_value: float | None = None
    unit: str
    period_label: str
    fiscal_year: int | None = None
    is_calculated: bool
    formula_note: str | None = None
    status_note: str | None = None


class FinancialAnalysisResponse(BaseModel):
    """Complete reported + calculated analysis for one company and period."""

    company_id: int
    company_name: str
    period_label: str
    fiscal_year: int | None = None
    unit: str
    reported_metrics: list[MetricItem]
    calculated_ratios: list[MetricItem]
    warnings: list[str] = Field(default_factory=list)


class CompanyItem(BaseModel):
    """Company profile summary with available periods."""

    id: int
    name: str
    ticker: str | None = None
    sector: str | None = None
    available_periods: list[str] = Field(default_factory=list)
    created_at: datetime


class ComparisonTarget(BaseModel):
    """Company and optional specific reporting period to compare."""

    company_id: int
    period_label: str | None = None


class CompanyComparisonRequest(BaseModel):
    """Request to compare two or more companies across available reporting periods."""

    targets: list[ComparisonTarget] = Field(..., min_length=2, max_length=6)
    include_llm_explanation: bool = False
    provider: Literal["ollama", "gemini"] | None = None


class ComparisonCompanySnapshot(BaseModel):
    """Normalized metrics and recorded risks for one company in a comparison."""

    company_id: int
    company_name: str
    period_label: str | None = None
    fiscal_year: int | None = None
    unit: str | None = None
    metrics: dict[str, float | None]
    reported_flags: dict[str, bool]
    risk_highlights: list[str] = Field(default_factory=list)


class CompanyComparisonResponse(BaseModel):
    """Multi-company comparison table, compatibility warnings, and optional AI explanation."""

    snapshots: list[ComparisonCompanySnapshot]
    comparison_metrics: list[str]
    period_mismatch_detected: bool
    unit_mismatch_detected: bool
    limitations: list[str] = Field(default_factory=list)
    llm_explanation: str | None = None
