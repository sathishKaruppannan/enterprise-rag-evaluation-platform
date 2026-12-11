"""Fans the same call out to two providers at once (ADR 0004's optional
dual-provider mode, e.g. LangSmith + Langfuse side by side for
comparison). Each provider already catches its own export failures (see
`noop.py`/`langsmith.py`/`langfuse.py`); this composite additionally
ensures one provider's failure never prevents the other from running.
"""

from __future__ import annotations

import logging
from typing import Any

from app.observability.base import ObservabilityProvider, SpanRecord

logger = logging.getLogger(__name__)


class DualObservabilityProvider:
    name = "dual"

    def __init__(self, providers: list[ObservabilityProvider]) -> None:
        self._providers = providers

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
        trace_ids = []
        for provider in self._providers:
            try:
                trace_id = provider.record_request_trace(
                    correlation_id=correlation_id,
                    request_name=request_name,
                    inputs=inputs,
                    outputs=outputs,
                    spans=spans,
                    duration_ms=duration_ms,
                    error=error,
                )
            except Exception:
                logger.warning("%s trace export failed in dual mode.", provider.name, exc_info=True)
                trace_id = None
            if trace_id:
                trace_ids.append(f"{provider.name}:{trace_id}")
        return ",".join(trace_ids) if trace_ids else None

    def flush(self) -> None:
        for provider in self._providers:
            try:
                provider.flush()
            except Exception:
                logger.warning("%s flush failed in dual mode.", provider.name, exc_info=True)
