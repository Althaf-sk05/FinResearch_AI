"""Application configuration loaded from environment variables and `.env`."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Centralized, typed configuration for FinResearch AI."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "FinResearch AI"
    app_env: Literal["development", "testing", "production"] = "development"
    log_level: str = "INFO"
    secret_key: str = "change-this-in-production-to-a-random-string"

    # Server & Frontend
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    frontend_port: int = 8501
    api_base_url: str = "http://127.0.0.1:8000/api/v1"

    # Database (SQLite default; PostgreSQL-ready URL supported)
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'finresearch.db').as_posix()}"

    # Storage & Upload Limits
    upload_dir: Path = BASE_DIR / "data" / "uploads"
    processed_dir: Path = BASE_DIR / "data" / "processed"
    vectorstore_dir: Path = BASE_DIR / "vectorstore"
    max_upload_size_mb: int = Field(default=25, ge=1, le=200)
    allowed_extensions: str = "pdf,docx,txt"

    # AI & LLM Providers
    default_llm_provider: Literal["ollama", "gemini"] = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_num_ctx: int = Field(default=4096, ge=512, le=32768)
    ollama_timeout_seconds: int = Field(default=120, ge=5, le=600)

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"

    # Embeddings & RAG
    embedding_provider: Literal["local", "gemini"] = "local"
    embedding_model: str = "all-MiniLM-L6-v2"
    gemini_embedding_model: str = "gemini-embedding-001"
    chroma_collection_name: str = "finresearch_documents"
    chunk_size: int = Field(default=900, ge=200, le=4000)
    chunk_overlap: int = Field(default=150, ge=0, le=1000)
    rag_top_k: int = Field(default=5, ge=1, le=20)

    # News
    news_request_timeout_seconds: int = Field(default=15, ge=3, le=60)
    news_max_articles_per_feed: int = Field(default=15, ge=1, le=50)

    @field_validator("gemini_api_key", mode="before")
    @classmethod
    def empty_secret_to_none(cls, value: object) -> object:
        """Treat empty string in `.env` as unset rather than a configured key."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("upload_dir", "processed_dir", "vectorstore_dir", mode="before")
    @classmethod
    def resolve_relative_path(cls, value: object) -> Path:
        """Resolve relative directory paths relative to the project root."""
        path = Path(str(value))
        return path if path.is_absolute() else (BASE_DIR / path).resolve()

    @property
    def allowed_extension_set(self) -> set[str]:
        """Return lowercase allowed extensions without leading dots."""
        return {
            ext.strip().lower().lstrip(".")
            for ext in self.allowed_extensions.split(",")
            if ext.strip()
        }

    @property
    def max_upload_size_bytes(self) -> int:
        """Return the configured maximum upload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_gemini_configured(self) -> bool:
        """Return True when a non-empty Gemini API key is present."""
        return self.gemini_api_key is not None and bool(
            self.gemini_api_key.get_secret_value().strip()
        )

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist yet."""
        for directory in (
            self.upload_dir,
            self.processed_dir,
            self.vectorstore_dir,
            BASE_DIR / "data",
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached Settings singleton."""
    settings = Settings()
    settings.ensure_directories()
    return settings
