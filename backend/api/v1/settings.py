"""Application settings endpoints (non-secret runtime configuration)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.core.config import Settings, get_settings
from backend.db.session import get_db
from backend.schemas.common import SettingsResponse, SettingsUpdateRequest
from backend.services.settings_service import (
    get_or_create_app_settings,
    to_settings_response,
    update_app_settings,
)

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("", response_model=SettingsResponse)
def read_settings(
    db: Session = Depends(get_db),
    env_settings: Settings = Depends(get_settings),
) -> SettingsResponse:
    """Return persisted runtime settings without exposing secrets."""
    record = get_or_create_app_settings(db, env_settings)
    return to_settings_response(record, env_settings)


@router.patch("", response_model=SettingsResponse)
def patch_settings(
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    env_settings: Settings = Depends(get_settings),
) -> SettingsResponse:
    """Update persisted runtime AI/RAG settings."""
    record = update_app_settings(db, payload, env_settings)
    return to_settings_response(record, env_settings)
