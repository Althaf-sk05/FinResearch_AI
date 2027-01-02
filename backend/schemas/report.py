"""Pydantic schemas for 10-section Research Report generation and export."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ReportGenerateRequest(BaseModel):
    """Parameters to assemble a structured research report from real platform data."""

    title: str | None = Field(default=None, max_length=300)
    company_id: int | None = None
    compare_company_ids: list[int] = Field(default_factory=list)
    document_ids: list[int] = Field(default_factory=list)
    use_llm: bool = False
    provider: Literal["ollama", "gemini"] | None = None


class ResearchReportSummary(BaseModel):
    """Report metadata summary."""

    id: int
    title: str
    company_id: int | None = None
    sources_used: list[str] = Field(default_factory=list)
    has_markdown: bool
    has_docx: bool
    has_pdf: bool
    created_at: datetime


class ResearchReportDetail(ResearchReportSummary):
    """Full structured report including 10 sections and rendered Markdown."""

    sections: dict[str, str]
    markdown_content: str
