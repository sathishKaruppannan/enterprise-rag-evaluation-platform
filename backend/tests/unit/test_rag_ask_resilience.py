"""Phase 4 acceptance criterion: "A simulated telemetry-export failure
(e.g. wrong endpoint) does not fail the underlying /rag/ask request."
Extended here to persistence failures too, since Phase 4 made
`/rag/ask` also write a `rag_requests` row on every call.

Builds its own app instance (not the `client`/`db_client` conftest
fixtures) so it can break `app.state` after startup in ways those
fixtures don't need to support.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.database.session import create_db_engine, create_session_factory
from app.main import create_app
from app.observability.base import SpanRecord


def _force_no_credentials_in_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("PROVIDER_MODE", "mock")
    monkeypatch.setenv("RETRIEVAL_MODE", "in_memory")


def test_ask_succeeds_when_db_is_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    _force_no_credentials_in_memory(monkeypatch)
    app = create_app()
    with TestClient(app) as test_client:
        # Session construction is lazy (no connection yet) - pointing the
        # factory at a port nothing listens on exercises the realistic
        # failure mode: the dependency resolves fine, but the actual
        # query inside create_rag_request fails.
        unreachable_engine = create_db_engine(
            "postgresql+psycopg://user:pass@localhost:1/nonexistent"
        )
        app.state.db_session_factory = create_session_factory(unreachable_engine)

        response = test_client.post(
            "/api/v1/rag/ask",
            json={"question": "Can an inactive dealer submit a loan application?"},
            headers={"X-API-Key": "dev-local-key"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "answered"


def test_ask_succeeds_when_observability_export_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    _force_no_credentials_in_memory(monkeypatch)
    app = create_app()
    with TestClient(app) as test_client:

        class _FailingObservabilityProvider:
            name = "simulated-failure"

            def record_request_trace(self, **kwargs: object) -> str | None:
                raise RuntimeError("simulated telemetry export failure (e.g. wrong endpoint)")

            def flush(self) -> None:
                pass

        app.state.observability_provider = _FailingObservabilityProvider()

        response = test_client.post(
            "/api/v1/rag/ask",
            json={"question": "Can an inactive dealer submit a loan application?"},
            headers={"X-API-Key": "dev-local-key"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "answered"


def test_noop_provider_never_raises_and_returns_no_trace_id() -> None:
    from app.observability.noop import NoopObservabilityProvider

    provider = NoopObservabilityProvider()
    trace_id = provider.record_request_trace(
        correlation_id="test-correlation-id",
        request_name="rag_ask",
        inputs={"question": "test"},
        outputs={"answer": "test"},
        spans=[SpanRecord(name="retrieve", run_type="retriever")],
        duration_ms=1.0,
    )
    assert trace_id is None
    provider.flush()  # must not raise
