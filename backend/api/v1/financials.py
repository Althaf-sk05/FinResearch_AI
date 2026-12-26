"""Financial statement analysis endpoints."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.schemas.financial import (
    CompanyItem,
    FinancialAnalysisResponse,
    FinancialStatementInput,
)
from backend.services.financial_service import (
    extract_financial_candidates_from_document,
    get_company_financials,
    list_companies_with_periods,
    save_financial_analysis,
)

router = APIRouter(prefix="/financials", tags=["Financial Analysis"])


@router.get("/companies", response_model=list[CompanyItem])
def get_companies(db: Session = Depends(get_db)) -> list[CompanyItem]:
    """List companies and their available reporting periods."""
    return list_companies_with_periods(db)


@router.post(
    "/analyze", response_model=FinancialAnalysisResponse, status_code=status.HTTP_201_CREATED
)
def analyze_financial_statements(
    payload: FinancialStatementInput,
    db: Session = Depends(get_db),
) -> FinancialAnalysisResponse:
    """Validate financial statement inputs, compute ratios, and persist reported vs calculated metrics."""
    return save_financial_analysis(db, payload)


@router.get("/companies/{company_id}", response_model=FinancialAnalysisResponse)
def read_company_financials(
    company_id: int,
    period_label: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> FinancialAnalysisResponse:
    """Retrieve reported metrics and calculated ratios for a company."""
    return get_company_financials(db=db, company_id=company_id, period_label=period_label)


@router.get("/extract-from-document/{document_id}")
def extract_from_document(
    document_id: int,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Extract candidate financial line items from an uploaded document for user review."""
    return extract_financial_candidates_from_document(db=db, document_id=document_id)
