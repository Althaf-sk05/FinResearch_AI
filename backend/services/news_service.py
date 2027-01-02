"""Public RSS financial news ingestion, filtering, and honest snippet summarization."""

from __future__ import annotations

import logging
from calendar import timegm
from datetime import date, datetime, time, timezone
from urllib.parse import quote_plus, urlparse

import feedparser
import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from ai_engine.llm.base import LLMMessage
from ai_engine.llm.manager import LLMProviderManager
from ai_engine.prompts.templates import NEWS_SUMMARY_SYSTEM_PROMPT
from backend.core.config import Settings
from backend.core.exceptions import ExternalServiceError, NotFoundError, ValidationError
from backend.models.analysis import NewsArticle
from backend.schemas.news_risk import NewsFetchRequest

logger = logging.getLogger(__name__)


def build_public_rss_feeds(query: str, custom_rss_url: str | None = None) -> list[tuple[str, str]]:
    """Build a list of (source_label, feed_url) pairs from permitted public RSS feeds."""
    if custom_rss_url:
        parsed = urlparse(custom_rss_url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValidationError("Custom RSS URL must be a valid http:// or https:// URL.")
        return [(parsed.netloc, custom_rss_url.strip())]

    encoded_query = quote_plus(f"{query.strip()} financial")
    return [
        (
            "Google News Finance RSS",
            f"https://news.google.com/rss/search?q={encoded_query}&hl=en-US&gl=US&ceid=US:en",
        ),
        (
            "Yahoo Finance RSS",
            "https://finance.yahoo.com/news/rssindex",
        ),
    ]


def is_valid_http_url(url: str) -> bool:
    """Validate that a news link uses HTTP/HTTPS and has a network host."""
    try:
        parsed = urlparse(url.strip())
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except Exception:
        return False


def _strip_html(raw_html: str | None) -> str:
    """Extract plain text from HTML snippets returned in RSS feeds."""
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    return " ".join(soup.get_text(" ", strip=True).split())


def _parse_entry_datetime(entry: dict) -> datetime | None:
    """Convert feedparser struct_time fields to a timezone-aware UTC datetime."""
    struct_time = entry.get("published_parsed") or entry.get("updated_parsed")
    if struct_time is None:
        return None
    try:
        timestamp = timegm(struct_time)
        return datetime.fromtimestamp(timestamp, tz=timezone.utc)
    except Exception:
        return None


def parse_rss_feed_xml(
    xml_bytes: bytes,
    default_source_name: str,
    topic_query: str,
    max_articles: int = 10,
    filter_keyword: str | None = None,
) -> list[dict[str, object]]:
    """Parse RSS XML bytes into validated article dictionaries without inventing fields."""
    feed = feedparser.parse(xml_bytes)
    feed_title = (getattr(feed, "feed", {}) or {}).get("title") or default_source_name
    articles: list[dict[str, object]] = []

    kw = (filter_keyword or "").strip().lower()
    for entry in getattr(feed, "entries", []):
        title = _strip_html(entry.get("title", ""))
        link = (entry.get("link") or "").strip()
        if not title or not is_valid_http_url(link):
            continue

        snippet = _strip_html(entry.get("summary") or entry.get("description") or "")
        if kw and kw not in title.lower() and kw not in snippet.lower():
            # Keep query-specific feeds (e.g. Google News search) even if query is split,
            # while filtering general feeds like Yahoo Finance top RSS.
            if "google news" not in default_source_name.lower():
                continue

        source_obj = entry.get("source")
        entry_source = (
            source_obj.get("title")
            if isinstance(source_obj, dict) and source_obj.get("title")
            else None
        ) or str(feed_title)

        published_at = _parse_entry_datetime(entry)
        pub_str = published_at.strftime("%Y-%m-%d") if published_at else "Unknown"
        articles.append(
            {
                "title": title[:500],
                "source_name": entry_source[:120],
                "article_url": link[:1000],
                "published_at": published_at,
                "event_date_note": (
                    f"RSS publication date: {pub_str}. "
                    "Event dates mentioned inside the headline/snippet may differ."
                ),
                "raw_snippet": snippet[:2000] if snippet else None,
                "topic_query": topic_query[:200],
            }
        )
        if len(articles) >= max_articles:
            break

    return articles


def fetch_and_store_news(
    db: Session,
    payload: NewsFetchRequest,
    settings: Settings,
) -> list[NewsArticle]:
    """Fetch public RSS news feeds, validate URLs/dates, and persist unique articles."""
    feeds = build_public_rss_feeds(payload.query, payload.custom_rss_url)
    collected: list[dict[str, object]] = []
    errors: list[str] = []

    headers = {"User-Agent": "FinResearchAI/0.1 (Educational Financial Research Tool)"}
    for source_label, url in feeds:
        try:
            response = httpx.get(
                url,
                headers=headers,
                timeout=float(settings.news_request_timeout_seconds),
                follow_redirects=True,
            )
            response.raise_for_status()
            parsed_items = parse_rss_feed_xml(
                xml_bytes=response.content,
                default_source_name=source_label,
                topic_query=payload.query,
                max_articles=payload.max_articles,
                filter_keyword=payload.query,
            )
            collected.extend(parsed_items)
        except Exception as exc:
            logger.warning("RSS feed fetch failed for '%s': %s", source_label, exc)
            errors.append(f"{source_label}: unavailable")

    if not collected and errors:
        raise ExternalServiceError(
            "Unable to fetch news from public RSS feeds right now (" + "; ".join(errors) + ")."
        )

    saved: list[NewsArticle] = []
    seen_urls: set[str] = set()
    for item in collected[: payload.max_articles]:
        url_str = str(item["article_url"])
        if url_str in seen_urls:
            continue
        seen_urls.add(url_str)

        existing = db.query(NewsArticle).filter(NewsArticle.article_url == url_str).first()
        if existing is not None:
            saved.append(existing)
            continue

        article = NewsArticle(
            company_id=payload.company_id,
            title=str(item["title"]),
            source_name=str(item["source_name"]),
            article_url=url_str,
            published_at=item["published_at"],  # type: ignore[arg-type]
            event_date_note=str(item["event_date_note"]),
            raw_snippet=str(item["raw_snippet"]) if item["raw_snippet"] else None,
            topic_query=str(item["topic_query"]),
        )
        db.add(article)
        db.flush()
        saved.append(article)

    db.commit()
    for article in saved:
        db.refresh(article)
    return saved


def list_news_articles(
    db: Session,
    query: str | None = None,
    company_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[NewsArticle]:
    """Filter stored news articles by company, topic text, or publication date range."""
    stmt = db.query(NewsArticle)
    if company_id is not None:
        stmt = stmt.filter(NewsArticle.company_id == company_id)
    if query and query.strip():
        like_term = f"%{query.strip()}%"
        stmt = stmt.filter(
            NewsArticle.title.ilike(like_term)
            | NewsArticle.topic_query.ilike(like_term)
            | NewsArticle.raw_snippet.ilike(like_term)
        )
    if date_from is not None:
        start_dt = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        stmt = stmt.filter(NewsArticle.published_at >= start_dt)
    if date_to is not None:
        end_dt = datetime.combine(date_to, time.max, tzinfo=timezone.utc)
        stmt = stmt.filter(NewsArticle.published_at <= end_dt)

    return stmt.order_by(NewsArticle.published_at.desc(), NewsArticle.id.desc()).all()


def summarize_news_article(
    db: Session,
    article_id: int,
    llm_manager: LLMProviderManager,
    provider_override: str | None = None,
) -> NewsArticle:
    """Summarize only the verified headline and RSS snippet without inventing full-article claims."""
    article = db.query(NewsArticle).filter(NewsArticle.id == article_id).first()
    if article is None:
        raise NotFoundError(f"News article {article_id} was not found.")

    pub_date = article.published_at.strftime("%Y-%m-%d") if article.published_at else "Unknown"
    snippet_text = article.raw_snippet or "(No RSS summary snippet provided; headline only.)"

    provider = llm_manager.get_provider(provider_name=provider_override)
    response = provider.generate(
        messages=[
            LLMMessage(role="system", content=NEWS_SUMMARY_SYSTEM_PROMPT),
            LLMMessage(
                role="user",
                content=(
                    f"Headline: {article.title}\n"
                    f"Source: {article.source_name}\n"
                    f"Publication Date: {pub_date}\n"
                    f"URL: {article.article_url}\n"
                    f"Available Snippet: {snippet_text}\n\n"
                    "Summarize key financial relevance based strictly on the text above, "
                    "and note clearly that only the headline/RSS snippet was analyzed."
                ),
            ),
        ],
        temperature=0.1,
        max_tokens=350,
    )
    article.ai_summary = response.text
    db.commit()
    db.refresh(article)
    return article
