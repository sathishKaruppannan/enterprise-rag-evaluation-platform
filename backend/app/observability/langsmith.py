"""LangSmith observability provider (ADR 0004).

Verified against current docs (Dec 2026) before writing this - manual,
non-decorator instrumentation (our spans are recorded after the fact, see
`app/observability/base.py`) uses `RunTree` directly: construct with
`name`/`run_type`/`inputs`, `.post()` to create it, `.create_child(...)`
for nested runs, `.end(outputs=...)` + `.patch()` to finish, and
`run.set(usage_metadata={"input_tokens": ..., "output_tokens": ...})` to
attach token usage (LangSmith computes its own cost estimate from that;
this project also persists its own independent estimate via
`app/observability/pricing.py`).

Only constructor/method arguments confirmed by documentation examples are
used here. `RunTree`'s error-reporting kwarg on `.end()` was not confirmed
by research, so an error is folded into `outputs` as an `"error"` key
instead of guessing at an unverified parameter name.

Credentials are passed via environment variables
(`LANGSMITH_API_KEY`/`LANGSMITH_PROJECT`/`LANGSMITH_ENDPOINT`), which is
`RunTree`'s documented configuration mechanism - this avoids guessing at
constructor kwargs (`client=`, `project_name=`, etc.) that weren't
confirmed either.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Literal, cast

from app.observability.base import SpanRecord

logger = logging.getLogger(__name__)

_RunType = Literal["tool", "chain", "llm", "retriever", "embedding", "prompt", "parser"]


class LangSmithObservabilityProvider:
    name = "langsmith"

    def __init__(self, *, api_key: str, project: str, endpoint: str | None = None) -> None:
        os.environ["LANGSMITH_API_KEY"] = api_key
        os.environ["LANGSMITH_PROJECT"] = project
        if endpoint:
            os.environ["LANGSMITH_ENDPOINT"] = endpoint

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
            from langsmith.run_trees import RunTree

            root = RunTree(
                name=request_name,
                run_type="chain",
                inputs={**inputs, "correlation_id": correlation_id},
            )
            root.post()

            for span in spans:
                child = root.create_child(
                    name=span.name,
                    run_type=cast(_RunType, span.run_type),
                    inputs=span.inputs,
                )
                child.post()
                if span.prompt_tokens is not None and span.completion_tokens is not None:
                    child.set(
                        usage_metadata={
                            "input_tokens": span.prompt_tokens,
                            "output_tokens": span.completion_tokens,
                            "total_tokens": span.prompt_tokens + span.completion_tokens,
                        }
                    )
                child_outputs = dict(span.outputs)
                if span.error:
                    child_outputs["error"] = span.error
                child.end(outputs=child_outputs)
                child.patch()

            root_outputs = dict(outputs)
            if error:
                root_outputs["error"] = error
            root.end(outputs=root_outputs)
            root.patch()
            return str(root.id)
        except Exception:
            logger.warning("LangSmith trace export failed - request is unaffected.", exc_info=True)
            return None

    def flush(self) -> None:
        try:
            from langsmith import Client

            Client().flush()
        except Exception:
            logger.warning("LangSmith flush failed.", exc_info=True)
