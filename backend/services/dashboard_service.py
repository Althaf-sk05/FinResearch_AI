"""Dashboard aggregation service returning strictly real database counts."""

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models.analysis import NewsArticle, ResearchReport, RiskAssessment
from backend.models.company import Company
from backend.models.document import UploadedDocument
from backend.models.research import ResearchSession
from backend.schemas.common import (
    DashboardSummaryResponse,
    RecentDocumentItem,
    RecentReportItem,
    RecentSessionItem,
)


def get_dashboard_summary(db: Session) -> DashboardSummaryResponse:
    """Compute real operational counts and recent activity from SQLite/PostgreSQL."""
    status_rows = (
        db.query(UploadedDocument.status, func.count(UploadedDocument.id))
        .group_by(UploadedDocument.status)
        .all()
    )
    breakdown: dict[str, int] = {"pending": 0, "processing": 0, "processed": 0, "failed": 0}
    for doc_status, count in status_rows:
        breakdown[doc_status] = int(count)

    total_documents = sum(breakdown.values())
    total_sessions = db.query(func.count(ResearchSession.id)).scalar() or 0
    total_reports = db.query(func.count(ResearchReport.id)).scalar() or 0
    total_companies = db.query(func.count(Company.id)).scalar() or 0
    total_news_articles = db.query(func.count(NewsArticle.id)).scalar() or 0
    total_risk_assessments = db.query(func.count(RiskAssessment.id)).scalar() or 0

    recent_docs = (
        db.query(UploadedDocument)
        .order_by(UploadedDocument.created_at.desc(), UploadedDocument.id.desc())
        .limit(5)
        .all()
    )
    recent_sessions = (
        db.query(ResearchSession)
        .order_by(ResearchSession.created_at.desc(), ResearchSession.id.desc())
        .limit(5)
        .all()
    )
    recent_reports = (
        db.query(ResearchReport)
        .order_by(ResearchReport.created_at.desc(), ResearchReport.id.desc())
        .limit(5)
        .all()
    )

    return DashboardSummaryResponse(
        total_documents=total_documents,
        processed_documents=breakdown["processed"],
        failed_documents=breakdown["failed"],
        total_sessions=int(total_sessions),
        total_reports=int(total_reports),
        total_companies=int(total_companies),
        total_news_articles=int(total_news_articles),
        total_risk_assessments=int(total_risk_assessments),
        document_status_breakdown=breakdown,
        recent_documents=[
            RecentDocumentItem(
                id=doc.id,
                original_filename=doc.original_filename,
                status=doc.status,
                detected_company_name=doc.detected_company_name,
                reporting_year=doc.reporting_year,
                created_at=doc.created_at,
            )
            for doc in recent_docs
        ],
        recent_sessions=[
            RecentSessionItem(
                id=sess.id,
                title=sess.title,
                active_provider=sess.active_provider,
                created_at=sess.created_at,
            )
            for sess in recent_sessions
        ],
        recent_reports=[
            RecentReportItem(
                id=rep.id,
                title=rep.title,
                created_at=rep.created_at,
            )
            for rep in recent_reports
        ],
    )
