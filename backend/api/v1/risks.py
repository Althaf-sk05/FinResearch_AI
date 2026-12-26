"""Risk Analysis API endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ai_engine.llm.manager import LLMProviderManager
from backend.api.deps import get_llm_manager_dep
from backend.db.session import get_db
from backend.schemas.news_risk import RiskAnalyzeRequest, RiskAssessmentResponse
from backend.services.risk_service import list_risk_assessments, run_risk_analysis

router = APIRouter(prefix="/risks", tags=["Risk Analysis"])


@router.post("/analyze", response_model=list[RiskAssessmentResponse])
def analyze_risks(
    payload: RiskAnalyzeRequest,
    db: Session = Depends(get_db),
    llm_manager: LLMProviderManager = Depends(get_llm_manager_dep),
) -> list[RiskAssessmentResponse]:
    """Identify evidence-backed financial, liquidity, debt, operational, and market risks."""
    risks = run_risk_analysis(db=db, payload=payload, llm_manager=llm_manager)
    return [RiskAssessmentResponse.model_validate(r, from_attributes=True) for r in risks]


@router.get("", response_model=list[RiskAssessmentResponse])
def get_risks(
    company_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[RiskAssessmentResponse]:
    """List saved risk assessments."""
    risks = list_risk_assessments(db=db, company_id=company_id)
    return [RiskAssessmentResponse.model_validate(r, from_attributes=True) for r in risks]
