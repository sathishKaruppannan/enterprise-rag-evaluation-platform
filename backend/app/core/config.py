from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parent
_DEFAULT_POLICIES_DIR = _REPO_ROOT / "data" / "policies"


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
    embedding_model: str = "text-embedding-3-small"

    retrieval_top_k: int = 5
    retrieval_min_score: float = 0.15

    policies_dir: Path = _DEFAULT_POLICIES_DIR


def get_settings() -> Settings:
    return Settings()
