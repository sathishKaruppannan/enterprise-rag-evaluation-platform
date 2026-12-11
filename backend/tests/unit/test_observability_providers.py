"""Tests for the LangSmith/Langfuse adapters' own wiring logic - never a
real network call. Both SDK classes are imported lazily inside the
adapter methods (see each module's docstring), so tests monkeypatch the
*module attribute* (`langsmith.run_trees.RunTree`, `langfuse.Langfuse`),
which the adapter's `from ... import ...` picks up on each call.
"""

from __future__ import annotations

import pytest

from app.observability.base import SpanRecord
from app.observability.dual import DualObservabilityProvider
from app.observability.langfuse import LangfuseObservabilityProvider
from app.observability.langsmith import LangSmithObservabilityProvider
from app.observability.pricing import estimate_generation_cost_usd


def _sample_spans() -> list[SpanRecord]:
    return [
        SpanRecord(name="retrieve", run_type="retriever", inputs={"q": "x"}, duration_ms=5.0),
        SpanRecord(
            name="generate",
            run_type="llm",
            inputs={"q": "x"},
            outputs={"answer": "y"},
            duration_ms=10.0,
            prompt_tokens=100,
            completion_tokens=20,
            cost_usd=0.001,
        ),
    ]


class _FakeRunTree:
    instances: list[_FakeRunTree] = []

    def __init__(self, *, name: str, run_type: str, inputs: dict) -> None:
        self.name = name
        self.run_type = run_type
        self.inputs = inputs
        self.id = "fake-run-id"
        self.children: list[_FakeRunTree] = []
        self.ended_outputs: dict | None = None
        self.usage_metadata: dict | None = None
        _FakeRunTree.instances.append(self)

    def post(self) -> None:
        pass

    def patch(self) -> None:
        pass

    def end(self, *, outputs: dict) -> None:
        self.ended_outputs = outputs

    def create_child(self, *, name: str, run_type: str, inputs: dict) -> _FakeRunTree:
        child = _FakeRunTree(name=name, run_type=run_type, inputs=inputs)
        self.children.append(child)
        return child

    def set(self, *, usage_metadata: dict) -> None:
        self.usage_metadata = usage_metadata


def test_langsmith_provider_records_nested_spans_and_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    _FakeRunTree.instances = []
    import langsmith.run_trees

    monkeypatch.setattr(langsmith.run_trees, "RunTree", _FakeRunTree)

    provider = LangSmithObservabilityProvider(api_key="fake", project="test-project")
    trace_id = provider.record_request_trace(
        correlation_id="corr-1",
        request_name="rag_ask",
        inputs={"question": "test"},
        outputs={"answer": "test answer"},
        spans=_sample_spans(),
        duration_ms=15.0,
    )
    assert trace_id == "fake-run-id"
    root = _FakeRunTree.instances[0]
    assert len(root.children) == 2
    generate_child = root.children[1]
    assert generate_child.usage_metadata == {
        "input_tokens": 100,
        "output_tokens": 20,
        "total_tokens": 120,
    }


def test_langsmith_provider_export_failure_returns_none(monkeypatch: pytest.MonkeyPatch) -> None:
    import langsmith.run_trees

    class _ExplodingRunTree:
        def __init__(self, **kwargs: object) -> None:
            raise RuntimeError("simulated LangSmith connection failure")

    monkeypatch.setattr(langsmith.run_trees, "RunTree", _ExplodingRunTree)

    provider = LangSmithObservabilityProvider(api_key="fake", project="test-project")
    trace_id = provider.record_request_trace(
        correlation_id="corr-2",
        request_name="rag_ask",
        inputs={},
        outputs={},
        spans=[],
        duration_ms=1.0,
    )
    assert trace_id is None


class _FakeLangfuseObservation:
    def __init__(self, *, name: str, as_type: str, **kwargs: object) -> None:
        self.name = name
        self.as_type = as_type
        self.kwargs = kwargs
        self.trace_id = "fake-trace-id"
        self.ended = False

    def end(self) -> None:
        self.ended = True


class _FakeLangfuseClient:
    instances: list[_FakeLangfuseClient] = []

    def __init__(self, *, public_key: str, secret_key: str, base_url: str) -> None:
        self.observations: list[_FakeLangfuseObservation] = []
        _FakeLangfuseClient.instances.append(self)

    def start_observation(
        self, *, name: str, as_type: str, **kwargs: object
    ) -> _FakeLangfuseObservation:
        observation = _FakeLangfuseObservation(name=name, as_type=as_type, **kwargs)
        self.observations.append(observation)
        return observation

    def flush(self) -> None:
        pass


def test_langfuse_provider_records_generation_with_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    _FakeLangfuseClient.instances = []
    import langfuse

    monkeypatch.setattr(langfuse, "Langfuse", _FakeLangfuseClient)

    provider = LangfuseObservabilityProvider(
        public_key="fake-public", secret_key="fake-secret", base_url="https://example.invalid"
    )
    trace_id = provider.record_request_trace(
        correlation_id="corr-3",
        request_name="rag_ask",
        inputs={"question": "test"},
        outputs={"answer": "test answer"},
        spans=_sample_spans(),
        duration_ms=15.0,
    )
    assert trace_id == "fake-trace-id"
    client = _FakeLangfuseClient.instances[0]
    # root span + retrieve span + generate observation
    assert len(client.observations) == 3
    generation = client.observations[-1]
    assert generation.as_type == "generation"
    assert generation.kwargs["usage_details"] == {"input": 100, "output": 20}
    assert generation.kwargs["cost_details"] == {"total": 0.001}
    assert all(obs.ended for obs in client.observations)


def test_langfuse_provider_export_failure_returns_none(monkeypatch: pytest.MonkeyPatch) -> None:
    import langfuse

    class _ExplodingLangfuse:
        def __init__(self, **kwargs: object) -> None:
            raise RuntimeError("simulated Langfuse connection failure")

    monkeypatch.setattr(langfuse, "Langfuse", _ExplodingLangfuse)

    with pytest.raises(RuntimeError):
        # Construction itself fails here (unlike LangSmith, Langfuse's
        # constructor is where the client is built) - this provider is
        # simply never wired into app.state in that case; see
        # app/main.py's _build_observability_provider, which doesn't
        # catch construction errors (a misconfigured provider should
        # fail fast at startup, not be silently inert).
        LangfuseObservabilityProvider(
            public_key="fake", secret_key="fake", base_url="https://example.invalid"
        )


def test_dual_provider_isolates_one_providers_failure_from_the_other() -> None:
    class _Working:
        name = "working"

        def record_request_trace(self, **kwargs: object) -> str | None:
            return "working-trace-id"

        def flush(self) -> None:
            pass

    class _Failing:
        name = "failing"

        def record_request_trace(self, **kwargs: object) -> str | None:
            raise RuntimeError("simulated failure")

        def flush(self) -> None:
            raise RuntimeError("simulated flush failure")

    dual = DualObservabilityProvider([_Failing(), _Working()])
    trace_id = dual.record_request_trace(
        correlation_id="corr-4",
        request_name="rag_ask",
        inputs={},
        outputs={},
        spans=[],
        duration_ms=1.0,
    )
    assert trace_id == "working:working-trace-id"
    dual.flush()  # must not raise despite _Failing.flush raising


def test_estimate_generation_cost_usd_known_model() -> None:
    cost = estimate_generation_cost_usd("gpt-4o-mini", prompt_tokens=1_000_000, completion_tokens=0)
    assert cost == pytest.approx(0.15)


def test_estimate_generation_cost_usd_unknown_model_returns_none() -> None:
    assert (
        estimate_generation_cost_usd("some-unknown-model", prompt_tokens=100, completion_tokens=10)
        is None
    )


def test_estimate_generation_cost_usd_missing_tokens_returns_none() -> None:
    assert (
        estimate_generation_cost_usd("gpt-4o-mini", prompt_tokens=None, completion_tokens=10)
        is None
    )
