"""Deterministic financial statement validation, extraction, and ratio calculation."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from backend.core.exceptions import NotFoundError, ValidationError
from backend.models.analysis import FinancialMetric
from backend.models.company import Company
from backend.models.document import DocumentChunk, UploadedDocument
from backend.schemas.financial import (
    CompanyItem,
    FinancialAnalysisResponse,
    FinancialStatementInput,
    MetricItem,
)

REPORTED_METRIC_SPECS: list[tuple[str, str, str]] = [
    # (field_name, statement_type, display_name)
    ("revenue", "income_statement", "Revenue"),
    ("previous_revenue", "income_statement", "Previous Period Revenue"),
    ("net_profit", "income_statement", "Net Profit"),
    ("current_assets", "balance_sheet", "Current Assets"),
    ("current_liabilities", "balance_sheet", "Current Liabilities"),
    ("total_assets", "balance_sheet", "Total Assets"),
    ("total_liabilities", "balance_sheet", "Total Liabilities"),
    ("total_debt", "balance_sheet", "Total Debt"),
    ("shareholders_equity", "balance_sheet", "Shareholders' Equity"),
    ("operating_cash_flow", "cash_flow", "Operating Cash Flow"),
    ("capital_expenditures", "cash_flow", "Capital Expenditures"),
]

_DOC_METRIC_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    (
        "revenue",
        "income_statement",
        re.compile(r"(?:total\s+)?revenue[:\s\$]+([0-9][0-9,\.]*)", re.I),
    ),
    (
        "net_profit",
        "income_statement",
        re.compile(r"(?:net\s+(?:profit|income))[:\s\$]+(-?[0-9][0-9,\.]*)", re.I),
    ),
    (
        "current_assets",
        "balance_sheet",
        re.compile(r"current\s+assets[:\s\$]+([0-9][0-9,\.]*)", re.I),
    ),
    (
        "current_liabilities",
        "balance_sheet",
        re.compile(r"current\s+liabilities[:\s\$]+([0-9][0-9,\.]*)", re.I),
    ),
    ("total_assets", "balance_sheet", re.compile(r"total\s+assets[:\s\$]+([0-9][0-9,\.]*)", re.I)),
    (
        "total_liabilities",
        "balance_sheet",
        re.compile(r"total\s+liabilities[:\s\$]+([0-9][0-9,\.]*)", re.I),
    ),
    ("total_debt", "balance_sheet", re.compile(r"total\s+debt[:\s\$]+([0-9][0-9,\.]*)", re.I)),
    (
        "shareholders_equity",
        "balance_sheet",
        re.compile(r"(?:shareholders'?|stockholders'?)\s+equity[:\s\$]+(-?[0-9][0-9,\.]*)", re.I),
    ),
    (
        "operating_cash_flow",
        "cash_flow",
        re.compile(r"operating\s+cash\s+flow[:\s\$]+(-?[0-9][0-9,\.]*)", re.I),
    ),
]


@dataclass(slots=True)
class RatioOutcome:
    """Deterministic ratio calculation result with formula and missing/zero diagnostics."""

    metric_name: str
    display_name: str
    value: float | None
    unit: str
    formula_note: str
    status_note: str | None = None


def _is_valid_number(value: float | None) -> bool:
    """Return True if value is a finite number."""
    return value is not None and math.isfinite(value)


def _safe_divide(
    numerator: float | None,
    denominator: float | None,
    scale: float = 1.0,
    precision: int = 4,
    missing_label: str = "Required inputs missing.",
    zero_label: str = "Denominator is zero; ratio is undefined.",
) -> tuple[float | None, str | None]:
    """Perform division with explicit missing-value and zero-denominator protection."""
    if not _is_valid_number(numerator) or not _is_valid_number(denominator):
        return None, missing_label
    if denominator == 0:
        return None, zero_label
    assert numerator is not None and denominator is not None
    return round((numerator / denominator) * scale, precision), None


def compute_financial_ratios(data: FinancialStatementInput) -> tuple[list[RatioOutcome], list[str]]:
    """Calculate standard financial ratios strictly from provided inputs without inventing data."""
    warnings: list[str] = []
    ratios: list[RatioOutcome] = []

    # 1. Revenue Growth: ((Current Revenue - Previous Revenue) / Previous Revenue) * 100
    if not _is_valid_number(data.revenue) or not _is_valid_number(data.previous_revenue):
        rev_growth, rev_note = None, "Requires both current revenue and previous revenue."
    elif data.previous_revenue == 0:
        rev_growth, rev_note = None, "Previous revenue is zero; revenue growth is undefined."
    else:
        assert data.revenue is not None and data.previous_revenue is not None
        rev_growth = round(
            ((data.revenue - data.previous_revenue) / data.previous_revenue) * 100.0, 2
        )
        rev_note = None
    ratios.append(
        RatioOutcome(
            metric_name="revenue_growth",
            display_name="Revenue Growth (%)",
            value=rev_growth,
            unit="%",
            formula_note="((Current Revenue - Previous Revenue) / Previous Revenue) * 100",
            status_note=rev_note,
        )
    )

    # 2. Net Profit Margin: (Net Profit / Revenue) * 100
    npm, npm_note = _safe_divide(
        data.net_profit,
        data.revenue,
        scale=100.0,
        precision=2,
        missing_label="Requires both net profit and revenue.",
        zero_label="Revenue is zero; net profit margin is undefined.",
    )
    ratios.append(
        RatioOutcome(
            metric_name="net_profit_margin",
            display_name="Net Profit Margin (%)",
            value=npm,
            unit="%",
            formula_note="(Net Profit / Revenue) * 100",
            status_note=npm_note,
        )
    )

    # 3. Current Ratio: Current Assets / Current Liabilities
    cr, cr_note = _safe_divide(
        data.current_assets,
        data.current_liabilities,
        scale=1.0,
        precision=2,
        missing_label="Requires both current assets and current liabilities.",
        zero_label="Current liabilities is zero; current ratio is undefined.",
    )
    ratios.append(
        RatioOutcome(
            metric_name="current_ratio",
            display_name="Current Ratio",
            value=cr,
            unit="x",
            formula_note="Current Assets / Current Liabilities",
            status_note=cr_note,
        )
    )

    # 4. Debt-to-Equity Ratio: Total Debt / Shareholders' Equity
    if _is_valid_number(data.shareholders_equity) and (data.shareholders_equity or 0) < 0:
        de_val, de_note = (
            None,
            "Shareholders' equity is negative; debt-to-equity ratio is not meaningful.",
        )
    else:
        de_val, de_note = _safe_divide(
            data.total_debt,
            data.shareholders_equity,
            scale=1.0,
            precision=2,
            missing_label="Requires both total debt and shareholders' equity.",
            zero_label="Shareholders' equity is zero; debt-to-equity is undefined.",
        )
    ratios.append(
        RatioOutcome(
            metric_name="debt_to_equity",
            display_name="Debt-to-Equity Ratio",
            value=de_val,
            unit="x",
            formula_note="Total Debt / Shareholders' Equity",
            status_note=de_note,
        )
    )

    # 5. Return on Assets: (Net Income / Total Assets) * 100
    roa, roa_note = _safe_divide(
        data.net_profit,
        data.total_assets,
        scale=100.0,
        precision=2,
        missing_label="Requires both net profit and total assets.",
        zero_label="Total assets is zero; return on assets is undefined.",
    )
    ratios.append(
        RatioOutcome(
            metric_name="return_on_assets",
            display_name="Return on Assets (%)",
            value=roa,
            unit="%",
            formula_note="(Net Income / Total Assets) * 100",
            status_note=roa_note,
        )
    )

    for ratio in ratios:
        if ratio.status_note:
            warnings.append(f"{ratio.display_name}: {ratio.status_note}")

    return ratios, warnings


def _infer_fiscal_year(period_label: str, explicit_year: int | None) -> int | None:
    if explicit_year is not None:
        return explicit_year
    match = re.search(r"(20[0-3][0-9])", period_label)
    return int(match.group(1)) if match else None


def save_financial_analysis(
    db: Session,
    payload: FinancialStatementInput,
) -> FinancialAnalysisResponse:
    """Persist reported metrics and computed ratios cleanly, replacing same company/period rows."""
    company = db.query(Company).filter(Company.name.ilike(payload.company_name)).first()
    if company is None:
        company = Company(name=payload.company_name, ticker=payload.ticker)
        db.add(company)
        db.flush()
    elif payload.ticker and not company.ticker:
        company.ticker = payload.ticker

    fiscal_year = _infer_fiscal_year(payload.period_label, payload.fiscal_year)

    # Replace existing metrics for the same company + period_label so edits stay clean
    (
        db.query(FinancialMetric)
        .filter(
            FinancialMetric.company_id == company.id,
            FinancialMetric.period_label == payload.period_label,
        )
        .delete(synchronize_session=False)
    )

    reported_items: list[MetricItem] = []
    for field_name, stmt_type, display_name in REPORTED_METRIC_SPECS:
        val = getattr(payload, field_name)
        if val is None:
            continue
        if not math.isfinite(val):
            raise ValidationError(f"Invalid non-finite number supplied for {display_name}.")
        row = FinancialMetric(
            company_id=company.id,
            source_document_id=payload.source_document_id,
            statement_type=stmt_type,
            metric_name=field_name,
            metric_value=float(val),
            unit=payload.unit,
            period_label=payload.period_label,
            fiscal_year=fiscal_year,
            is_calculated=False,
            formula_note="Reported input",
        )
        db.add(row)
        db.flush()
        reported_items.append(
            MetricItem(
                id=row.id,
                statement_type=stmt_type,
                metric_name=field_name,
                display_name=display_name,
                metric_value=row.metric_value,
                unit=payload.unit,
                period_label=payload.period_label,
                fiscal_year=fiscal_year,
                is_calculated=False,
                formula_note="Reported input",
            )
        )

    if not reported_items:
        raise ValidationError("Provide at least one financial statement number to analyze.")

    ratios, warnings = compute_financial_ratios(payload)
    calculated_items: list[MetricItem] = []
    for ratio in ratios:
        row = FinancialMetric(
            company_id=company.id,
            source_document_id=payload.source_document_id,
            statement_type="calculated_ratio",
            metric_name=ratio.metric_name,
            metric_value=ratio.value,
            unit=ratio.unit,
            period_label=payload.period_label,
            fiscal_year=fiscal_year,
            is_calculated=True,
            formula_note=ratio.formula_note,
        )
        db.add(row)
        db.flush()
        calculated_items.append(
            MetricItem(
                id=row.id,
                statement_type="calculated_ratio",
                metric_name=ratio.metric_name,
                display_name=ratio.display_name,
                metric_value=ratio.value,
                unit=ratio.unit,
                period_label=payload.period_label,
                fiscal_year=fiscal_year,
                is_calculated=True,
                formula_note=ratio.formula_note,
                status_note=ratio.status_note,
            )
        )

    db.commit()
    return FinancialAnalysisResponse(
        company_id=company.id,
        company_name=company.name,
        period_label=payload.period_label,
        fiscal_year=fiscal_year,
        unit=payload.unit,
        reported_metrics=reported_items,
        calculated_ratios=calculated_items,
        warnings=warnings,
    )


def list_companies_with_periods(db: Session) -> list[CompanyItem]:
    """List companies alongside available financial periods."""
    companies = db.query(Company).order_by(Company.name.asc()).all()
    results: list[CompanyItem] = []
    for comp in companies:
        periods = sorted(
            {
                m.period_label
                for m in db.query(FinancialMetric.period_label)
                .filter(FinancialMetric.company_id == comp.id)
                .all()
            },
            reverse=True,
        )
        results.append(
            CompanyItem(
                id=comp.id,
                name=comp.name,
                ticker=comp.ticker,
                sector=comp.sector,
                available_periods=periods,
                created_at=comp.created_at,
            )
        )
    return results


def get_company_financials(
    db: Session,
    company_id: int,
    period_label: str | None = None,
) -> FinancialAnalysisResponse:
    """Retrieve stored reported metrics and calculated ratios for a company and period."""
    company = db.query(Company).filter(Company.id == company_id).first()
    if company is None:
        raise NotFoundError(f"Company {company_id} was not found.")

    query = db.query(FinancialMetric).filter(FinancialMetric.company_id == company_id)
    if period_label:
        query = query.filter(FinancialMetric.period_label == period_label)
    else:
        latest = query.order_by(
            FinancialMetric.fiscal_year.desc(), FinancialMetric.id.desc()
        ).first()
        if latest is None:
            raise NotFoundError(f"No financial metrics recorded for company '{company.name}'.")
        period_label = latest.period_label
        query = db.query(FinancialMetric).filter(
            FinancialMetric.company_id == company_id,
            FinancialMetric.period_label == period_label,
        )

    rows = query.order_by(FinancialMetric.id.asc()).all()
    if not rows:
        raise NotFoundError(
            f"No financial metrics found for '{company.name}' in period '{period_label}'."
        )

    display_map = {name: disp for name, _, disp in REPORTED_METRIC_SPECS}
    ratio_display = {
        "revenue_growth": "Revenue Growth (%)",
        "net_profit_margin": "Net Profit Margin (%)",
        "current_ratio": "Current Ratio",
        "debt_to_equity": "Debt-to-Equity Ratio",
        "return_on_assets": "Return on Assets (%)",
    }

    reported: list[MetricItem] = []
    calculated: list[MetricItem] = []
    warnings: list[str] = []

    for row in rows:
        item = MetricItem(
            id=row.id,
            statement_type=row.statement_type,
            metric_name=row.metric_name,
            display_name=display_map.get(
                row.metric_name, ratio_display.get(row.metric_name, row.metric_name)
            ),
            metric_value=row.metric_value,
            unit=row.unit,
            period_label=row.period_label,
            fiscal_year=row.fiscal_year,
            is_calculated=row.is_calculated,
            formula_note=row.formula_note,
            status_note="Value unavailable (missing input or zero denominator)."
            if row.is_calculated and row.metric_value is None
            else None,
        )
        if row.is_calculated:
            calculated.append(item)
            if item.metric_value is None:
                warnings.append(f"{item.display_name}: unavailable for {period_label}.")
        else:
            reported.append(item)

    unit = reported[0].unit if reported else "USD"
    fiscal_year = rows[0].fiscal_year
    return FinancialAnalysisResponse(
        company_id=company.id,
        company_name=company.name,
        period_label=period_label,
        fiscal_year=fiscal_year,
        unit=unit,
        reported_metrics=reported,
        calculated_ratios=calculated,
        warnings=warnings,
    )


def extract_financial_candidates_from_document(
    db: Session,
    document_id: int,
) -> dict[str, object]:
    """Scan an uploaded document's chunks for explicit financial figures without fabricating values."""
    doc = db.query(UploadedDocument).filter(UploadedDocument.id == document_id).first()
    if doc is None:
        raise NotFoundError(f"Document {document_id} was not found.")

    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )
    full_text = "\n".join(c.content for c in chunks)

    extracted: dict[str, float | None] = {}
    for metric_name, _stmt, pattern in _DOC_METRIC_PATTERNS:
        match = pattern.search(full_text)
        if match:
            raw_num = match.group(1).replace(",", "")
            try:
                extracted[metric_name] = float(raw_num)
            except ValueError:
                extracted[metric_name] = None
        else:
            extracted[metric_name] = None

    return {
        "document_id": doc.id,
        "original_filename": doc.original_filename,
        "company_name": doc.detected_company_name or "",
        "period_label": f"FY{doc.reporting_year}" if doc.reporting_year else "",
        "fiscal_year": doc.reporting_year,
        "extracted_fields": extracted,
        "note": "Review extracted values against the source report before saving.",
    }
