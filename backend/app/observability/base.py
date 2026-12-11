"""Common observability interface (ADR 0004): the RAG request path depends
only on this, never on the LangSmith or Langfuse SDKs directly, so either
can be enabled independently (or neither, via `noop.py`) without touching
business logic.

Spans are recorded **after the fact**, not via live instrumentation
threaded through `RagService`: `RagService` already times its own
retrieval/generation steps for its own telemetry (see
`app/services/rag_service.py`'s `RequestTelemetry`), so recording a
completed `SpanRecord` list here - rather than wrapping real work in
provider-specific context managers - keeps this module's failure modes
fully isolated from the online request path (CLAUDE.md: telemetry export
failures must never fail a successful business request).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class SpanRecord:
    name: str
    run_type: str  # "retriever" | "llm" | "chain"
    inputs: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    duration_ms: float = 0.0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost_usd: float | None = None
    error: str | None = None


class ObservabilityProvider(Protocol):
    name: str

    def record_request_trace(
        self,
        *,
        correlation_id: str,
        request_name: str,
        inputs: dict[str, Any],
        outputs: dict[str, Any],
        spans: list[SpanRecord],
        duration_ms: float,
        error: str | None = None,
    ) -> str | None:
        """Records one full request as a trace with child spans.

        Returns the external trace id if the provider assigns one, else
        `None`. Implementations must catch their own exceptions internally
        and return `None` on failure rather than raising - this method is
        called from the request path and must never be the reason a
        request fails (see `app/api/v1/rag.py`, which wraps this call in
        its own `try`/`except` as a second layer of defense, and
        `tests/unit/test_observability_providers.py`'s simulated-failure
        test).
        """
        ...

    def flush(self) -> None: ...
