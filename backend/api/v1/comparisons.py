"""Multi-company comparison endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ai_engine.llm.manager import LLMProviderManager
from backend.api.deps import get_llm_manager_dep
from backend.db.session import get_db
from backend.schemas.financial import CompanyComparisonRequest, CompanyComparisonResponse
from backend.services.comparison_service import compare_companies

router = APIRouter(prefix="/comparisons", tags=["Company Comparison"])


@router.post("", response_model=CompanyComparisonResponse)
def run_company_comparison(
    payload: CompanyComparisonRequest,
    db: Session = Depends(get_db),
    llm_manager: LLMProviderManager = Depends(get_llm_manager_dep),
) -> CompanyComparisonResponse:
    """Compare two or more companies across metrics, risks, and reporting periods."""
    return compare_companies(db=db, payload=payload, llm_manager=llm_manager)
