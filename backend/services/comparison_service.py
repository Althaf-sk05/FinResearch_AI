"""Multi-company comparison service with period/unit compatibility checks."""

from __future__ import annotations

from sqlalchemy.orm import Session

from ai_engine.llm.base import LLMMessage
from ai_engine.llm.manager import LLMProviderManager
from ai_engine.prompts.templates import COMPARISON_SYSTEM_PROMPT
from backend.core.exceptions import NotFoundError, ValidationError
from backend.models.analysis import FinancialMetric, RiskAssessment
from backend.models.company import Company
from backend.schemas.financial import (
    CompanyComparisonRequest,
    CompanyComparisonResponse,
    ComparisonCompanySnapshot,
)

COMPARISON_METRIC_KEYS: list[str] = [
    "revenue",
    "revenue_growth",
    "net_profit",
    "net_profit_margin",
    "total_assets",
    "total_liabilities",
    "total_debt",
    "operating_cash_flow",
]


def compare_companies(
    db: Session,
    payload: CompanyComparisonRequest,
    llm_manager: LLMProviderManager | None = None,
) -> CompanyComparisonResponse:
    """Compare two or more companies, explicitly surfacing missing metrics or period mismatches."""
    if len(payload.targets) < 2:
        raise ValidationError("Select at least two companies to run a comparison.")

    snapshots: list[ComparisonCompanySnapshot] = []
    limitations: list[str] = []

    for target in payload.targets:
        company = db.query(Company).filter(Company.id == target.company_id).first()
        if company is None:
            raise NotFoundError(f"Company {target.company_id} was not found.")

        period = target.period_label
        if period is None:
            latest = (
                db.query(FinancialMetric)
                .filter(FinancialMetric.company_id == company.id)
                .order_by(FinancialMetric.fiscal_year.desc(), FinancialMetric.id.desc())
                .first()
            )
            period = latest.period_label if latest else None

        metrics_map: dict[str, float | None] = {key: None for key in COMPARISON_METRIC_KEYS}
        reported_flags: dict[str, bool] = {}
        fiscal_year: int | None = None
        unit: str | None = None

        if period:
            rows = (
                db.query(FinancialMetric)
                .filter(
                    FinancialMetric.company_id == company.id,
                    FinancialMetric.period_label == period,
                )
                .all()
            )
            for row in rows:
                if row.metric_name in metrics_map:
                    metrics_map[row.metric_name] = row.metric_value
                    reported_flags[row.metric_name] = not row.is_calculated
                if fiscal_year is None and row.fiscal_year is not None:
                    fiscal_year = row.fiscal_year
                if unit is None and not row.is_calculated:
                    unit = row.unit
        else:
            limitations.append(f"No financial statement metrics found for '{company.name}'.")

        missing_keys = [k for k, v in metrics_map.items() if v is None]
        if missing_keys and period:
            limitations.append(f"{company.name} ({period}) is missing: {', '.join(missing_keys)}.")

        risks = (
            db.query(RiskAssessment)
            .filter(RiskAssessment.company_id == company.id)
            .order_by(RiskAssessment.created_at.desc())
            .limit(5)
            .all()
        )
        risk_highlights = [f"[{r.severity.upper()} - {r.category}] {r.description}" for r in risks]

        snapshots.append(
            ComparisonCompanySnapshot(
                company_id=company.id,
                company_name=company.name,
                period_label=period,
                fiscal_year=fiscal_year,
                unit=unit,
                metrics=metrics_map,
                reported_flags=reported_flags,
                risk_highlights=risk_highlights,
            )
        )

    periods = {s.period_label for s in snapshots if s.period_label is not None}
    units = {s.unit for s in snapshots if s.unit is not None}
    period_mismatch = len(periods) > 1
    unit_mismatch = len(units) > 1

    if period_mismatch:
        period_desc = ", ".join(f"{s.company_name}: {s.period_label}" for s in snapshots)
        limitations.insert(
            0,
            f"Incompatible reporting periods detected ({period_desc}). "
            "Interpret cross-company comparisons with caution.",
        )
    if unit_mismatch:
        unit_desc = ", ".join(f"{s.company_name}: {s.unit}" for s in snapshots)
        limitations.insert(
            0,
            f"Unit mismatch detected ({unit_desc}). Values are not normalized across currencies/scales.",
        )

    llm_explanation: str | None = None
    if payload.include_llm_explanation and llm_manager is not None:
        provider = llm_manager.get_provider(provider_name=payload.provider)
        summary_lines = []
        for snap in snapshots:
            summary_lines.append(
                f"Company: {snap.company_name} | Period: {snap.period_label or 'N/A'} | "
                f"Unit: {snap.unit or 'N/A'} | Metrics: {snap.metrics} | "
                f"Risks: {snap.risk_highlights or ['None recorded']}"
            )
        limitation_text = "\n".join(f"- {lim}" for lim in limitations) or "None"
        res = provider.generate(
            messages=[
                LLMMessage(role="system", content=COMPARISON_SYSTEM_PROMPT),
                LLMMessage(
                    role="user",
                    content=(
                        "Compare these companies strictly based on the verified data:\n\n"
                        + "\n".join(summary_lines)
                        + f"\n\nKnown Limitations:\n{limitation_text}"
                    ),
                ),
            ],
            temperature=0.1,
            max_tokens=800,
        )
        llm_explanation = res.text

    return CompanyComparisonResponse(
        snapshots=snapshots,
        comparison_metrics=COMPARISON_METRIC_KEYS,
        period_mismatch_detected=period_mismatch,
        unit_mismatch_detected=unit_mismatch,
        limitations=limitations,
        llm_explanation=llm_explanation,
    )
