from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import get_settings
from app.database.session import create_db_engine, create_session_factory
from app.main import create_app
from app.providers.mock_provider import MockEmbeddingProvider
from app.services.document_service import DocumentIngestionService

_BACKEND_DIR = Path(__file__).resolve().parents[1]


def _force_no_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """`PROVIDER_MODE=mock` alone only governs the RAG embedding/LLM
    provider selection - `RagasEvaluator` is wired from
    `settings.openai_api_key` directly (see `app/main.py`), so if a real
    key is sitting in `backend/.env` (e.g. left over from a manual live
    smoke test), RAGAS would silently make real paid calls during tests
    without this.

    Note: `monkeypatch.delenv("OPENAI_API_KEY")` is NOT sufficient here -
    pydantic-settings reads `backend/.env` directly (`SettingsConfigDict
    (env_file=".env")`), independent of `os.environ`, and only a real
    process environment variable takes precedence over a `.env` file
    value - an *absent* one does not. Setting it to the empty string
    (falsy, same as `None` in every `if settings.openai_api_key:` check
    in this codebase) is what actually overrides the file.
    """
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("PROVIDER_MODE", "mock")


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # Force the Phase 1 in-memory retriever (RETRIEVAL_MODE defaults to
    # "pgvector" since Phase 2) so these tests stay infra-free and don't
    # need Postgres reachable.
    _force_no_credentials(monkeypatch)
    monkeypatch.setenv("RETRIEVAL_MODE", "in_memory")
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def api_key_header() -> dict[str, str]:
    return {"X-API-Key": "dev-local-key"}


def _postgres_reachable() -> bool:
    try:
        engine = create_engine(
            get_settings().database_url,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 2},
        )
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except Exception:
        return False


POSTGRES_AVAILABLE = _postgres_reachable()


@pytest.fixture(scope="session")
def pg_session_factory():
    """Every DB-dependent test depends on this fixture, directly or via
    `ingested_corpus`/`db_session`/`db_client` - so a single reachability
    check here cleanly skips the entire DB-dependent test set (rather than
    failing) when Postgres isn't running, e.g. a plain `pytest` run without
    `docker compose up -d postgres` first.
    """
    if not POSTGRES_AVAILABLE:
        pytest.skip(
            "Postgres not reachable at DATABASE_URL - run "
            "`docker compose up -d postgres` to enable these tests."
        )

    settings = get_settings()
    alembic_cfg = AlembicConfig(str(_BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(alembic_cfg, "head")

    engine = create_db_engine(settings.database_url)
    factory = create_session_factory(engine)
    yield factory
    engine.dispose()


@pytest.fixture(scope="session")
def ingested_corpus(pg_session_factory):
    """Ingests the real synthetic corpus into Postgres once per test
    session, via the deterministic mock embedding provider. Idempotent -
    safe even if a previous manual `scripts/ingest_documents.py` run (with
    mock or live embeddings) already populated this database; re-ingesting
    with mock embeddings here will update embeddings to the mock vectors
    for any version whose content_hash it doesn't already match.
    """
    settings = get_settings()
    embedding_provider = MockEmbeddingProvider(dim=settings.embedding_dimension)
    with pg_session_factory() as session:
        service = DocumentIngestionService(session, embedding_provider)
        results = service.ingest_directory(settings.policies_dir)
        session.commit()
    return results


@pytest.fixture
def db_session(pg_session_factory) -> Iterator[Session]:
    session = pg_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def db_client(monkeypatch: pytest.MonkeyPatch, ingested_corpus) -> Iterator[TestClient]:
    _force_no_credentials(monkeypatch)
    monkeypatch.setenv("RETRIEVAL_MODE", "pgvector")
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
