"""Business logic for reading and updating non-secret runtime settings."""

from sqlalchemy.orm import Session

from backend.core.config import Settings
from backend.core.exceptions import ValidationError
from backend.models.settings import ApplicationSettings
from backend.schemas.common import SettingsResponse, SettingsUpdateRequest


def get_or_create_app_settings(
    db: Session,
    env_settings: Settings,
) -> ApplicationSettings:
    """Fetch the singleton ApplicationSettings row, initializing it from env if absent."""
    record = db.query(ApplicationSettings).order_by(ApplicationSettings.id.asc()).first()
    if record is None:
        record = ApplicationSettings(
            llm_provider=env_settings.default_llm_provider,
            ollama_model=env_settings.ollama_model,
            gemini_model=env_settings.gemini_model,
            embedding_model=env_settings.embedding_model,
            chunk_size=env_settings.chunk_size,
            chunk_overlap=env_settings.chunk_overlap,
            rag_top_k=env_settings.rag_top_k,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
    return record


def to_settings_response(
    record: ApplicationSettings,
    env_settings: Settings,
) -> SettingsResponse:
    """Map ORM settings and safe environment capabilities to an API response."""
    return SettingsResponse(
        llm_provider=record.llm_provider,  # type: ignore[arg-type]
        ollama_model=record.ollama_model,
        gemini_model=record.gemini_model,
        gemini_api_key_configured=env_settings.is_gemini_configured,
        embedding_model=record.embedding_model,
        chunk_size=record.chunk_size,
        chunk_overlap=record.chunk_overlap,
        rag_top_k=record.rag_top_k,
        max_upload_size_mb=env_settings.max_upload_size_mb,
        allowed_extensions=sorted(env_settings.allowed_extension_set),
    )


def update_app_settings(
    db: Session,
    payload: SettingsUpdateRequest,
    env_settings: Settings,
) -> ApplicationSettings:
    """Apply validated partial updates to ApplicationSettings."""
    record = get_or_create_app_settings(db, env_settings)
    updates = payload.model_dump(exclude_none=True)

    next_chunk_size = updates.get("chunk_size", record.chunk_size)
    next_chunk_overlap = updates.get("chunk_overlap", record.chunk_overlap)
    if next_chunk_overlap >= next_chunk_size:
        raise ValidationError("chunk_overlap must be strictly smaller than chunk_size.")

    for field_name, field_value in updates.items():
        setattr(record, field_name, field_value)

    db.commit()
    db.refresh(record)
    return record
