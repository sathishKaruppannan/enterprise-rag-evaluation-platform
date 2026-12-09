from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # Force deterministic, network-free providers regardless of whatever
    # OPENAI_API_KEY happens to be set in the host shell - tests must never
    # make a live API call (CLAUDE.md rule 5/8).
    monkeypatch.setenv("PROVIDER_MODE", "mock")
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def api_key_header() -> dict[str, str]:
    return {"X-API-Key": "dev-local-key"}
