"""Shared Pytest fixtures providing isolated test databases and FastAPI clients."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from backend.core.config import Settings, get_settings
from backend.db.session import create_db_engine, get_db, init_db
from backend.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    """Create isolated Settings pointing to temporary directories and SQLite DB."""
    settings = Settings(
        app_env="testing",
        database_url=f"sqlite:///{(tmp_path / 'test_finresearch.db').as_posix()}",
        upload_dir=tmp_path / "uploads",
        processed_dir=tmp_path / "processed",
        vectorstore_dir=tmp_path / "vectorstore",
        gemini_api_key="test-secret-do-not-expose",  # type: ignore[arg-type]
    )
    settings.ensure_directories()
    return settings


@pytest.fixture()
def db_session(test_settings: Settings) -> Generator[Session, None, None]:
    """Provide a clean SQLite database session per test."""
    engine = create_db_engine(test_settings.database_url)
    init_db(engine)
    testing_session_local = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    session = testing_session_local()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def api_client(
    db_session: Session,
    test_settings: Settings,
) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the isolated test DB and settings."""
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_get_settings() -> Settings:
        return test_settings

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = _override_get_settings

    with TestClient(app) as client:
        yield client
