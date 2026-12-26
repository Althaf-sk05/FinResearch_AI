"""Research Report generation and MD/DOCX/PDF export endpoints."""

from typing import Literal

from fastapi import APIRouter, Depends, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ai_engine.llm.manager import LLMProviderManager
from backend.api.deps import get_llm_manager_dep
from backend.core.config import Settings, get_settings
from backend.db.session import get_db
from backend.models.analysis import ResearchReport
from backend.schemas.report import (
    ReportGenerateRequest,
    ResearchReportDetail,
    ResearchReportSummary,
)
from backend.services.report_service import (
    generate_research_report,
    get_report_export_path,
    get_report_or_404,
    list_reports,
)

router = APIRouter(prefix="/reports", tags=["Research Reports"])


def _to_summary(rep: ResearchReport) -> ResearchReportSummary:
    return ResearchReportSummary(
        id=rep.id,
        title=rep.title,
        company_id=rep.company_id,
        sources_used=rep.sources_used or [],
        has_markdown=bool(rep.markdown_path),
        has_docx=bool(rep.docx_path),
        has_pdf=bool(rep.pdf_path),
        created_at=rep.created_at,
    )


@router.post("/generate", response_model=ResearchReportDetail, status_code=status.HTTP_201_CREATED)
def create_report(
    payload: ReportGenerateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    llm_manager: LLMProviderManager = Depends(get_llm_manager_dep),
) -> ResearchReportDetail:
    """Generate a 10-section research report and export MD, DOCX, and PDF files."""
    rep = generate_research_report(
        db=db,
        payload=payload,
        settings=settings,
        llm_manager=llm_manager,
    )
    return ResearchReportDetail(
        **_to_summary(rep).model_dump(),
        sections=rep.sections or {},
        markdown_content=rep.markdown_content,
    )


@router.get("", response_model=list[ResearchReportSummary])
def get_reports(db: Session = Depends(get_db)) -> list[ResearchReportSummary]:
    """List generated financial research reports."""
    return [_to_summary(r) for r in list_reports(db)]


@router.get("/{report_id}", response_model=ResearchReportDetail)
def get_report_detail(report_id: int, db: Session = Depends(get_db)) -> ResearchReportDetail:
    """Retrieve a generated research report with all sections."""
    rep = get_report_or_404(db, report_id)
    return ResearchReportDetail(
        **_to_summary(rep).model_dump(),
        sections=rep.sections or {},
        markdown_content=rep.markdown_content,
    )


@router.get("/{report_id}/export/{export_format}")
def export_report(
    report_id: int,
    export_format: Literal["md", "docx", "pdf"],
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Download a generated research report in Markdown, DOCX, or PDF format."""
    path, media_type, filename = get_report_export_path(
        db=db,
        report_id=report_id,
        export_format=export_format,
        settings=settings,
    )
    return FileResponse(path=str(path), media_type=media_type, filename=filename)
