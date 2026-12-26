"""Financial News Research API endpoints."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ai_engine.llm.manager import LLMProviderManager
from backend.api.deps import get_llm_manager_dep
from backend.core.config import Settings, get_settings
from backend.db.session import get_db
from backend.schemas.news_risk import (
    NewsArticleResponse,
    NewsFetchRequest,
    NewsSummarizeRequest,
)
from backend.services.news_service import (
    fetch_and_store_news,
    list_news_articles,
    summarize_news_article,
)

router = APIRouter(prefix="/news", tags=["Financial News"])


@router.post("/fetch", response_model=list[NewsArticleResponse])
def fetch_news(
    payload: NewsFetchRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[NewsArticleResponse]:
    """Fetch articles from permitted public RSS feeds and store verified metadata."""
    articles = fetch_and_store_news(db=db, payload=payload, settings=settings)
    return [NewsArticleResponse.model_validate(a, from_attributes=True) for a in articles]


@router.get("", response_model=list[NewsArticleResponse])
def get_news(
    query: str | None = Query(default=None),
    company_id: int | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[NewsArticleResponse]:
    """Search and filter saved financial news articles."""
    articles = list_news_articles(
        db=db,
        query=query,
        company_id=company_id,
        date_from=date_from,
        date_to=date_to,
    )
    return [NewsArticleResponse.model_validate(a, from_attributes=True) for a in articles]


@router.post("/{article_id}/summarize", response_model=NewsArticleResponse)
def summarize_news(
    article_id: int,
    payload: NewsSummarizeRequest | None = None,
    db: Session = Depends(get_db),
    llm_manager: LLMProviderManager = Depends(get_llm_manager_dep),
) -> NewsArticleResponse:
    """Generate an honest AI summary from an article's headline and RSS snippet."""
    article = summarize_news_article(
        db=db,
        article_id=article_id,
        llm_manager=llm_manager,
        provider_override=payload.provider if payload else None,
    )
    return NewsArticleResponse.model_validate(article, from_attributes=True)
