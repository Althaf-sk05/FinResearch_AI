"""Evidence-backed financial, liquidity, debt, operational, market, and regulatory risk analysis."""

from __future__ import annotations

import json
import re

from sqlalchemy.orm import Session

from ai_engine.llm.base import LLMMessage
from ai_engine.llm.manager import LLMProviderManager
from ai_engine.prompts.templates import RISK_ANALYSIS_SYSTEM_PROMPT
from backend.core.exceptions import ValidationError
from backend.models.analysis import FinancialMetric, NewsArticle, RiskAssessment
from backend.models.document import DocumentChunk, UploadedDocument
from backend.schemas.news_risk import RiskAnalyzeRequest

VALID_CATEGORIES = {
    "financial",
    "liquidity",
    "debt",
    "operational",
    "business",
    "market",
    "regulatory",
}
VALID_SEVERITIES = {"low", "medium", "high", "critical"}

_RISK_KEYWORD_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    (
        "liquidity",
        "medium",
        re.compile(
            r"\b(liquidity\s+(?:risk|pressure|shortfall)|cash\s+burn|working\s+capital\s+deficit)\b",
            re.I,
        ),
    ),
    (
        "debt",
        "medium",
        re.compile(
            r"\b(debt\s+(?:burden|covenant|refinancing)|high\s+leverage|credit\s+downgrade)\b", re.I
        ),
    ),
    (
        "regulatory",
        "medium",
        re.compile(
            r"\b(regulatory\s+(?:investigation|fine|compliance|risk)|antitrust|litigation)\b", re.I
        ),
    ),
    (
        "operational",
        "medium",
        re.compile(
            r"\b(supply\s+chain\s+disruption|cybersecurity|system\s+outage|operational\s+risk)\b",
            re.I,
        ),
    ),
    (
        "market",
        "medium",
        re.compile(
            r"\b(foreign\s+exchange\s+volatility|interest\s+rate\s+risk|macroeconomic\s+headwind|demand\s+slowdown)\b",
            re.I,
        ),
    ),
]


def _extract_metric_risks(db: Session, company_id: int) -> list[RiskAssessment]:
    """Derive deterministic, evidence-backed risks from recorded financial metrics."""
    rows = (
        db.query(FinancialMetric)
        .filter(FinancialMetric.company_id == company_id)
        .order_by(FinancialMetric.fiscal_year.desc(), FinancialMetric.id.desc())
        .all()
    )
    if not rows:
        return []

    latest_period = rows[0].period_label
    period_rows = [r for r in rows if r.period_label == latest_period]
    by_name = {r.metric_name: r for r in period_rows if r.metric_value is not None}

    findings: list[RiskAssessment] = []

    cr = by_name.get("current_ratio")
    if cr and cr.metric_value is not None and cr.metric_value < 1.2:
        sev = "high" if cr.metric_value < 1.0 else "medium"
        findings.append(
            RiskAssessment(
                company_id=company_id,
                source_document_id=cr.source_document_id,
                category="liquidity",
                severity=sev,
                description=f"Short-term liquidity coverage is tight in {latest_period}.",
                supporting_evidence=f"Calculated Current Ratio is {cr.metric_value:.2f}x (below 1.20x buffer).",
                source_reference=f"Financial Analysis ({latest_period})",
                relevant_metric=f"Current Ratio: {cr.metric_value:.2f}x",
                uncertainty_note=(
                    "Ratio is a point-in-time balance sheet snapshot and excludes undrawn credit lines."
                ),
            )
        )

    de = by_name.get("debt_to_equity")
    if de and de.metric_value is not None and de.metric_value > 1.5:
        sev = "high" if de.metric_value > 2.0 else "medium"
        findings.append(
            RiskAssessment(
                company_id=company_id,
                source_document_id=de.source_document_id,
                category="debt",
                severity=sev,
                description=f"Elevated financial leverage observed in {latest_period}.",
                supporting_evidence=f"Calculated Debt-to-Equity ratio is {de.metric_value:.2f}x.",
                source_reference=f"Financial Analysis ({latest_period})",
                relevant_metric=f"Debt-to-Equity: {de.metric_value:.2f}x",
                uncertainty_note=(
                    "Acceptable leverage varies by industry; maturity schedule and interest coverage are not captured here."
                ),
            )
        )

    npm = by_name.get("net_profit_margin")
    if npm and npm.metric_value is not None and npm.metric_value < 0:
        findings.append(
            RiskAssessment(
                company_id=company_id,
                source_document_id=npm.source_document_id,
                category="financial",
                severity="high",
                description=f"Negative net profitability recorded in {latest_period}.",
                supporting_evidence=f"Net Profit Margin is {npm.metric_value:.2f}%.",
                source_reference=f"Financial Analysis ({latest_period})",
                relevant_metric=f"Net Profit Margin: {npm.metric_value:.2f}%",
                uncertainty_note=(
                    "Losses may reflect one-time restructuring items rather than recurring operating weakness."
                ),
            )
        )

    ocf = by_name.get("operating_cash_flow")
    if ocf and ocf.metric_value is not None and ocf.metric_value < 0:
        findings.append(
            RiskAssessment(
                company_id=company_id,
                source_document_id=ocf.source_document_id,
                category="liquidity",
                severity="high",
                description=f"Negative operating cash flow in {latest_period}.",
                supporting_evidence=f"Reported Operating Cash Flow is {ocf.metric_value:,.2f} {ocf.unit}.",
                source_reference=f"Cash Flow Statement ({latest_period})",
                relevant_metric=f"Operating Cash Flow: {ocf.metric_value:,.2f} {ocf.unit}",
                uncertainty_note=(
                    "Single-period working capital swings can temporarily depress operating cash flow."
                ),
            )
        )

    return findings


def _extract_document_keyword_risks(
    db: Session,
    company_id: int | None,
    document_ids: list[int] | None,
) -> list[RiskAssessment]:
    """Identify explicit risk disclosures inside indexed document chunks."""
    doc_query = db.query(UploadedDocument).filter(UploadedDocument.status == "processed")
    if document_ids:
        doc_query = doc_query.filter(UploadedDocument.id.in_(document_ids))
    elif company_id is not None:
        doc_query = doc_query.filter(UploadedDocument.company_id == company_id)

    docs = doc_query.all()
    findings: list[RiskAssessment] = []
    seen_pairs: set[tuple[int, str]] = set()

    for doc in docs:
        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == doc.id)
            .order_by(DocumentChunk.chunk_index.asc())
            .all()
        )
        for chunk in chunks:
            for category, severity, pattern in _RISK_KEYWORD_RULES:
                match = pattern.search(chunk.content)
                if not match or (doc.id, category) in seen_pairs:
                    continue
                seen_pairs.add((doc.id, category))
                excerpt = chunk.content[:320] + ("..." if len(chunk.content) > 320 else "")
                page_txt = f"Page {chunk.page_number}" if chunk.page_number else "Page N/A"
                findings.append(
                    RiskAssessment(
                        company_id=doc.company_id or company_id,
                        source_document_id=doc.id,
                        category=category,
                        severity=severity,
                        description=f"Document discloses potential {category} risk factors ('{match.group(0)}').",
                        supporting_evidence=excerpt,
                        source_reference=f"{doc.original_filename} ({page_txt})",
                        relevant_metric=None,
                        uncertainty_note=(
                            "Identified from disclosed text excerpt; actual likelihood and financial impact require broader context."
                        ),
                    )
                )
    return findings


def _extract_news_keyword_risks(db: Session, company_id: int | None) -> list[RiskAssessment]:
    """Scan saved news headlines/snippets for verifiable risk signals."""
    query = db.query(NewsArticle)
    if company_id is not None:
        query = query.filter(NewsArticle.company_id == company_id)
    articles = query.order_by(NewsArticle.published_at.desc()).limit(20).all()

    findings: list[RiskAssessment] = []
    for article in articles:
        combined = f"{article.title} {article.raw_snippet or ''}"
        for category, severity, pattern in _RISK_KEYWORD_RULES:
            match = pattern.search(combined)
            if not match:
                continue
            findings.append(
                RiskAssessment(
                    company_id=article.company_id or company_id,
                    source_article_id=article.id,
                    category=category,
                    severity=severity,
                    description=f"Recent news mentions {category}-related theme ('{match.group(0)}').",
                    supporting_evidence=article.raw_snippet or article.title,
                    source_reference=f"{article.source_name}: {article.article_url}",
                    relevant_metric=None,
                    uncertainty_note=(
                        "Derived from RSS headline/snippet only; full article details were not verified."
                    ),
                )
            )
            break
    return findings


def _extract_llm_risks(
    db: Session,
    company_id: int | None,
    document_ids: list[int] | None,
    llm_manager: LLMProviderManager,
    provider_override: str | None,
) -> list[RiskAssessment]:
    """Optionally ask the LLM to synthesize structured risks strictly from stored chunks."""
    chunk_query = db.query(DocumentChunk, UploadedDocument).join(
        UploadedDocument, DocumentChunk.document_id == UploadedDocument.id
    )
    if document_ids:
        chunk_query = chunk_query.filter(UploadedDocument.id.in_(document_ids))
    elif company_id is not None:
        chunk_query = chunk_query.filter(UploadedDocument.company_id == company_id)

    rows = chunk_query.order_by(DocumentChunk.id.asc()).limit(8).all()
    if not rows:
        return []

    evidence_text = "\n\n".join(
        f"[{doc.original_filename}, Page {chunk.page_number or 'N/A'}] {chunk.content}"
        for chunk, doc in rows
    )[:6000]

    provider = llm_manager.get_provider(provider_name=provider_override)
    prompt = (
        "Extract up to 3 distinct, evidence-backed risks from the excerpts below as a JSON array.\n"
        "Each object must have keys: category (financial|liquidity|debt|operational|business|market|regulatory), "
        "severity (low|medium|high|critical), description, supporting_evidence, source_reference, uncertainty_note.\n"
        "Return ONLY valid JSON.\n\n"
        f"<excerpts>\n{evidence_text}\n</excerpts>"
    )
    res = provider.generate(
        messages=[
            LLMMessage(role="system", content=RISK_ANALYSIS_SYSTEM_PROMPT),
            LLMMessage(role="user", content=prompt),
        ],
        temperature=0.1,
        max_tokens=700,
    )

    json_match = re.search(r"\[.*\]", res.text, re.DOTALL)
    if not json_match:
        return []
    try:
        items = json.loads(json_match.group(0))
    except json.JSONDecodeError:
        return []

    parsed: list[RiskAssessment] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        cat = str(item.get("category", "business")).lower()
        sev = str(item.get("severity", "medium")).lower()
        if cat not in VALID_CATEGORIES:
            cat = "business"
        if sev not in VALID_SEVERITIES:
            sev = "medium"
        desc = str(item.get("description", "")).strip()
        evid = str(item.get("supporting_evidence", "")).strip()
        src = str(item.get("source_reference", "Uploaded document")).strip()
        uncert = str(
            item.get(
                "uncertainty_note",
                "Extracted by AI from partial document excerpts; verify against full filings.",
            )
        ).strip()
        if desc and evid:
            parsed.append(
                RiskAssessment(
                    company_id=company_id,
                    category=cat,
                    severity=sev,
                    description=desc,
                    supporting_evidence=evid,
                    source_reference=src[:500],
                    relevant_metric=None,
                    uncertainty_note=uncert,
                )
            )
    return parsed


def run_risk_analysis(
    db: Session,
    payload: RiskAnalyzeRequest,
    llm_manager: LLMProviderManager | None = None,
) -> list[RiskAssessment]:
    """Run evidence-backed risk analysis across metrics, documents, and news."""
    if payload.company_id is None and not payload.document_ids:
        raise ValidationError(
            "Select a company or at least one uploaded document to analyze risks."
        )

    findings: list[RiskAssessment] = []
    if payload.company_id is not None:
        findings.extend(_extract_metric_risks(db, payload.company_id))
    findings.extend(_extract_document_keyword_risks(db, payload.company_id, payload.document_ids))
    if payload.include_news:
        findings.extend(_extract_news_keyword_risks(db, payload.company_id))
    if payload.use_llm and llm_manager is not None:
        findings.extend(
            _extract_llm_risks(
                db=db,
                company_id=payload.company_id,
                document_ids=payload.document_ids,
                llm_manager=llm_manager,
                provider_override=payload.provider,
            )
        )

    for item in findings:
        db.add(item)
    db.commit()
    for item in findings:
        db.refresh(item)
    return findings


def list_risk_assessments(db: Session, company_id: int | None = None) -> list[RiskAssessment]:
    """List saved risk assessments newest first."""
    stmt = db.query(RiskAssessment)
    if company_id is not None:
        stmt = stmt.filter(RiskAssessment.company_id == company_id)
    return stmt.order_by(RiskAssessment.created_at.desc(), RiskAssessment.id.desc()).all()
