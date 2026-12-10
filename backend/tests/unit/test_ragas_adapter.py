"""Tests for the RAGAS adapter's own wiring logic - never a real network
call. The "no credentials" path needs nothing else. The "computed"/"error"
paths construct a real `RagasEvaluator` (object construction only, no
network) and monkeypatch the lazily-imported `ragas.metrics.collections`
classes it stores on `self._collections`, so we verify our result-shaping
and error-handling code without ever calling a live LLM.
"""

from __future__ import annotations

import pytest

from app.evaluation.ragas.adapter import RagasEvaluator


class _FakeRagasResult:
    def __init__(self, value: float, reason: str | None = None) -> None:
        self.value = value
        self.reason = reason


class _FakeMetric:
    def __init__(self, **kwargs: object) -> None:
        del kwargs

    async def ascore(self, **kwargs: object) -> _FakeRagasResult:
        del kwargs
        return _FakeRagasResult(0.87, reason="fake reason for testing")


class _FailingMetric:
    def __init__(self, **kwargs: object) -> None:
        del kwargs

    async def ascore(self, **kwargs: object) -> _FakeRagasResult:
        del kwargs
        raise RuntimeError("simulated RAGAS failure")


async def test_no_credentials_skips_every_metric() -> None:
    evaluator = RagasEvaluator(
        openai_api_key=None, llm_model="gpt-4o-mini", embedding_model="text-embedding-3-small"
    )
    assert evaluator.is_available is False

    faithfulness = await evaluator.evaluate_faithfulness(question="q", answer="a", contexts=["c"])
    assert faithfulness.status == "skipped_no_credentials"
    assert faithfulness.value is None

    all_results = await evaluator.evaluate_all(
        question="q", answer="a", contexts=["c"], reference="r"
    )
    assert len(all_results) == 5
    assert all(r.status == "skipped_no_credentials" for r in all_results)


async def test_computed_path_with_monkeypatched_collections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evaluator = RagasEvaluator(
        openai_api_key="sk-test-not-a-real-key",
        llm_model="gpt-4o-mini",
        embedding_model="text-embedding-3-small",
    )
    assert evaluator.is_available is True
    assert evaluator._collections is not None

    for name in (
        "Faithfulness",
        "ContextPrecision",
        "ContextRecall",
        "AnswerRelevancy",
        "FactualCorrectness",
    ):
        monkeypatch.setattr(evaluator._collections, name, _FakeMetric)

    results = await evaluator.evaluate_all(
        question="What is the minimum credit score?",
        answer="620.",
        contexts=["The minimum qualifying credit score is 620."],
        reference="620.",
    )
    assert len(results) == 5
    assert [r.name for r in results] == [
        "faithfulness",
        "context_precision",
        "context_recall",
        "answer_relevancy",
        "factual_correctness",
    ]
    for result in results:
        assert result.status == "computed"
        assert result.value == 0.87
        assert result.reason == "fake reason for testing"


async def test_error_path_with_monkeypatched_collections(monkeypatch: pytest.MonkeyPatch) -> None:
    evaluator = RagasEvaluator(
        openai_api_key="sk-test-not-a-real-key",
        llm_model="gpt-4o-mini",
        embedding_model="text-embedding-3-small",
    )
    assert evaluator._collections is not None
    monkeypatch.setattr(evaluator._collections, "Faithfulness", _FailingMetric)

    result = await evaluator.evaluate_faithfulness(question="q", answer="a", contexts=["c"])
    assert result.status == "error"
    assert result.value is None
    assert "simulated RAGAS failure" in (result.error or "")
