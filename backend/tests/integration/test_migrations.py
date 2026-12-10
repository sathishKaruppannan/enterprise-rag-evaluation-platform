"""Migration tests. Skip (not fail) when Postgres isn't reachable - see
`pg_session_factory` in conftest.py. A full destructive downgrade/upgrade
round-trip was verified manually against this same schema (see
`evidence/phase-2-pgvector-smoke-test.md`); these tests cover what's safe
to run repeatedly in a shared test database: idempotent re-apply and
schema-shape correctness.
"""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

from alembic import command
from app.core.config import get_settings

_BACKEND_DIR = Path(__file__).resolve().parents[2]


def _alembic_config() -> AlembicConfig:
    cfg = AlembicConfig(str(_BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    return cfg


def test_vector_extension_installed(pg_session_factory) -> None:
    with pg_session_factory() as session:
        extensions = session.execute(text("SELECT extname FROM pg_extension")).scalars().all()
    assert "vector" in extensions


def test_expected_tables_and_columns_exist(pg_session_factory) -> None:
    with pg_session_factory() as session:
        inspector = inspect(session.get_bind())
        tables = set(inspector.get_table_names())
        assert {"documents", "document_versions", "document_chunks"} <= tables

        chunk_columns = {c["name"] for c in inspector.get_columns("document_chunks")}
        assert {
            "id",
            "document_version_id",
            "chunk_index",
            "text",
            "embedding",
            "embedding_model",
        } <= chunk_columns

        indexes = {idx["name"] for idx in inspector.get_indexes("document_chunks")}
        assert "ix_document_chunks_text_fts" in indexes


def test_alembic_version_is_at_head(pg_session_factory) -> None:
    cfg = _alembic_config()
    expected_head = ScriptDirectory.from_config(cfg).get_current_head()
    with pg_session_factory() as session:
        version = session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == expected_head


def test_migration_upgrade_is_idempotent(pg_session_factory) -> None:
    # Re-running `alembic upgrade head` against an already-migrated database
    # must be a safe no-op - this is exactly what happens every time the app
    # or test suite starts against a database that's already current.
    command.upgrade(_alembic_config(), "head")  # must not raise
