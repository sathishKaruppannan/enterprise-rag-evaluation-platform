from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parent
_DEFAULT_POLICIES_DIR = _REPO_ROOT / "data" / "policies"
_DEFAULT_DATASETS_DIR = _REPO_ROOT / "data" / "datasets"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "local"
    log_level: str = "INFO"
    rag_api_key: str = "dev-local-key"

    # "auto" picks OpenAI if an API key is configured, else falls back to the
    # mock providers (with a warning log). Tests force "mock" explicitly via
    # an env var override so they never depend on - or accidentally call -
    # whatever OPENAI_API_KEY happens to be set in the host shell.
    provider_mode: str = "auto"

    openai_api_key: str | None = None
    llm_generation_model: str = "gpt-4o-mini"
    llm_evaluator_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    # Must match the pgvector column width in alembic/versions/0001_initial_schema.py
    # (see ADR 0003/0007) - text-embedding-3-small's native dimension.
    embedding_dimension: int = 1536

    retrieval_top_k: int = 5
    retrieval_min_score: float = 0.15

    policies_dir: Path = _DEFAULT_POLICIES_DIR
    datasets_dir: Path = _DEFAULT_DATASETS_DIR

    # "in_memory" (Phase 1 baseline, no DB needed - used by default in tests)
    # or "pgvector" (Phase 2 persistent hybrid retrieval - the production
    # default, requires DATABASE_URL and an already-migrated, ingested DB).
    retrieval_mode: str = "pgvector"
    # Host port 5433, not 5432: this machine runs an unrelated native
    # Postgres on 5432 for other projects - our docker-compose Postgres is
    # mapped to 5433 on the host to avoid colliding with it. Inside the
    # docker-compose network, the api container reaches it as
    # postgres:5432 (see docker-compose.yml's DATABASE_URL override).
    database_url: str = "postgresql+psycopg://rag_user:rag_password@localhost:5433/rag_eval"

    # "noop" (default, zero credentials) | "langsmith" | "langfuse" | "dual"
    observability_provider: str = "noop"
    langsmith_api_key: str | None = None
    langsmith_project: str = "enterprise-rag-evaluation-platform"
    langsmith_endpoint: str | None = None
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    # Not LANGFUSE_HOST - the current (v5) SDK only reads LANGFUSE_BASE_URL
    # and silently ignores LANGFUSE_HOST, falling back to the default host
    # (ADR 0003 addendum / ADR 0008).
    langfuse_base_url: str = "https://cloud.langfuse.com"

    # Host port 6380, not 6379: this machine runs an unrelated native Redis
    # on 6379 for other projects, same reasoning as DATABASE_URL's 5433
    # (ADR 0009). Inside docker-compose, worker/api reach it as redis:6379.
    celery_broker_url: str = "redis://localhost:6380/0"
    celery_result_backend: str = "redis://localhost:6380/1"
    # Bump when evaluation scoring logic changes meaningfully - part of the
    # idempotency key (rag_request_id + evaluator_version) so a logic
    # change produces a fresh score instead of being silently skipped as
    # "already evaluated" (app/workers/evaluation_tasks.py).
    evaluator_version: str = "v1"

    # Comma-separated origins the dashboard (Phase 7) is served from - the
    # Vite dev server's default port locally, overridden in docker-compose
    # for the containerized frontend. A plain comma-separated string, not
    # list[str], sidesteps pydantic-settings parsing an env var as JSON.
    cors_origins: str = "http://localhost:5173"


def get_settings() -> Settings:
    return Settings()
