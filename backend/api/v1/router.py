"""Aggregate all API v1 routers."""

from fastapi import APIRouter

from backend.api.v1 import (
    chat,
    comparisons,
    dashboard,
    documents,
    financials,
    health,
    news,
    providers,
    reports,
    risks,
    settings,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(settings.router)
api_router.include_router(dashboard.router)
api_router.include_router(documents.router)
api_router.include_router(chat.router)
api_router.include_router(providers.router)
api_router.include_router(financials.router)
api_router.include_router(comparisons.router)
api_router.include_router(news.router)
api_router.include_router(risks.router)
api_router.include_router(reports.router)
