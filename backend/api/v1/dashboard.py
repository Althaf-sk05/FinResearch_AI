"""Dashboard summary endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.schemas.common import DashboardSummaryResponse
from backend.services.dashboard_service import get_dashboard_summary

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
def read_dashboard_summary(db: Session = Depends(get_db)) -> DashboardSummaryResponse:
    """Return real application metrics and recent activity."""
    return get_dashboard_summary(db)
