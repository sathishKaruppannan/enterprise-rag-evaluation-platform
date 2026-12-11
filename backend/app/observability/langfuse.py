"""Langfuse observability provider (ADR 0004).

Verified against current docs (Dec 2026) AND against the installed SDK's
own type stubs (via `mypy`, which caught two parameter-shape mistakes the
docs alone didn't make obvious - see ADR 0008):
- Client: `Langfuse(public_key=..., secret_key=..., base_url=...)`. Note
  `base_url`, not `host` - the SDK v5 environment variable is
  `LANGFUSE_BASE_URL`; `LANGFUSE_HOST` is a v3-era name the current SDK
  silently ignores (falls back to `https://cloud.langfuse.com`).
- `langfuse.start_observation(name=..., as_type=..., input=..., output=...,
  usage_details=..., cost_details=..., model=...)` - `as_type` is a
  `Literal` (e.g. `"span"`, `"generation"`, `"retriever"`, `"chain"`, ...)
  with a *different* overload per value; `usage_details`/`cost_details`/
  `model` are accepted directly in this one call for the `"generation"`
  overload, not via a later `.update()` - confirmed by mypy's reported
  overload signatures, not assumed.
- `.end()` finishes the observation; `langfuse.flush()`.

**Known simplifications:**
- Nesting child observations under a parent via this explicit
  (non-context-manager) API was not confirmed by research - only the
  context-manager variant (`start_as_current_observation`) had a
  documented nesting example. Each span is recorded as its own top-level
  observation (siblings, not parent/child) rather than guessing at an
  unverified nesting call - still real traces with real cost/token data in
  the Langfuse UI, just without a nested tree for one request.
- `as_type` is a different overload per literal value, and mypy can only
  resolve a call against one overload at a time - it cannot dispatch on a
  runtime string or a `Literal` union. Only two concrete branches are
  used here (`"generation"` for LLM spans, `"span"` for everything else)
  rather than mapping each `SpanRecord.run_type` to its own Langfuse
  observation subtype (`"retriever"`, `"chain"`, etc.), which would need
  one `if`/`elif` arm per literal to stay type-safe for no real benefit
  at this project's scale.
"""

from __future__ import annotations

import logging
from typing import Any

from app.observability.base import SpanRecord

logger = logging.getLogger(__name__)


class LangfuseObservabilityProvider:
    name = "langfuse"

    def __init__(self, *, public_key: str, secret_key: str, base_url: str) -> None:
        from langfuse import Langfuse

        self._client = Langfuse(public_key=public_key, secret_key=secret_key, base_url=base_url)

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
        try:
            root_output: dict[str, Any] = {**outputs, "duration_ms": duration_ms}
            if error:
                root_output["error"] = error
            root = self._client.start_observation(
                name=request_name,
                as_type="span",
                input={**inputs, "correlation_id": correlation_id},
                output=root_output,
            )
            trace_id = getattr(root, "trace_id", None)
            root.end()

            for span in spans:
                span_output: dict[str, Any] = {**span.outputs, "duration_ms": span.duration_ms}
                if span.error:
                    span_output["error"] = span.error

                observation: Any
                if span.run_type == "llm":
                    usage_details = None
                    if span.prompt_tokens is not None and span.completion_tokens is not None:
                        usage_details = {
                            "input": span.prompt_tokens,
                            "output": span.completion_tokens,
                        }
                    cost_details = {"total": span.cost_usd} if span.cost_usd is not None else None
                    observation = self._client.start_observation(
                        name=span.name,
                        as_type="generation",
                        input=span.inputs,
                        output=span_output,
                        usage_details=usage_details,
                        cost_details=cost_details,
                    )
                else:
                    observation = self._client.start_observation(
                        name=span.name, as_type="span", input=span.inputs, output=span_output
                    )
                observation.end()

            return str(trace_id) if trace_id else None
        except Exception:
            logger.warning("Langfuse trace export failed - request is unaffected.", exc_info=True)
            return None

    def flush(self) -> None:
        try:
            self._client.flush()
        except Exception:
            logger.warning("Langfuse flush failed.", exc_info=True)
