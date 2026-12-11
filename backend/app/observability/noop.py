"""Default observability provider: writes nothing externally, assigns no
trace id, never fails. This is what makes the app runnable with zero
observability credentials (`OBSERVABILITY_PROVIDER=noop`, the default).
"""

from __future__ import annotations

import logging
from typing import Any

from app.observability.base import SpanRecord

logger = logging.getLogger(__name__)


class NoopObservabilityProvider:
    name = "noop"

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
        logger.debug(
            "noop observability: %s correlation_id=%s duration_ms=%.1f spans=%d",
            request_name,
            correlation_id,
            duration_ms,
            len(spans),
        )
        return None

    def flush(self) -> None:
        pass
