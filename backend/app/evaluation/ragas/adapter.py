"""Thin adapter over RAGAS v0.4's collections API
(`ragas.metrics.collections`), verified against current docs Dec 2026 - see
ADR 0003's Phase 3 addendum. There is no documented way to exercise a
RAGAS metric's actual LLM-judge logic without a real, credentialed client,
so this adapter only constructs live scorer objects when `openai_api_key`
is configured; every method otherwise returns an explicit
`skipped_no_credentials` result rather than a fabricated score
(CLAUDE.md rule 4).

The `ragas`/`langchain`/`pandas` import chain is heavy - it's deferred
until a key is actually present, so a plain `/rag/ask`-only deployment
never pays that cold-start cost (ADR 0001's online/offline separation).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

RagasMetricStatus = Literal["computed", "error", "skipped_no_credentials"]


@dataclass(frozen=True)
class RagasMetricResult:
    name: str
    status: RagasMetricStatus
    value: float | None = None
    reason: str | None = None
    error: str | None = None


class RagasEvaluator:
    def __init__(self, *, openai_api_key: str | None, llm_model: str, embedding_model: str) -> None:
        self._available = bool(openai_api_key)
        self._llm = None
        self._embeddings = None
        self._collections = None
        if self._available:
            from openai import AsyncOpenAI
            from ragas.embeddings.base import embedding_factory
            from ragas.llms import llm_factory
            from ragas.metrics import collections as ragas_collections

            client = AsyncOpenAI(api_key=openai_api_key)
            self._llm = llm_factory(llm_model, client=client)
            self._embeddings = embedding_factory("openai", model=embedding_model, client=client)
            self._collections = ragas_collections

    @property
    def is_available(self) -> bool:
        return self._available

    async def evaluate_faithfulness(
        self, *, question: str, answer: str, contexts: list[str]
    ) -> RagasMetricResult:
        if not self._available or self._collections is None:
            return RagasMetricResult("faithfulness", "skipped_no_credentials")
        try:
            scorer = self._collections.Faithfulness(llm=self._llm)
            result = await scorer.ascore(
                user_input=question, response=answer, retrieved_contexts=contexts
            )
            return RagasMetricResult(
                "faithfulness",
                "computed",
                value=result.value,
                reason=getattr(result, "reason", None),
            )
        except Exception as exc:
            return RagasMetricResult("faithfulness", "error", error=str(exc))

    async def evaluate_context_precision(
        self, *, question: str, reference: str, contexts: list[str]
    ) -> RagasMetricResult:
        if not self._available or self._collections is None:
            return RagasMetricResult("context_precision", "skipped_no_credentials")
        try:
            scorer = self._collections.ContextPrecision(llm=self._llm)
            result = await scorer.ascore(
                user_input=question, reference=reference, retrieved_contexts=contexts
            )
            return RagasMetricResult(
                "context_precision",
                "computed",
                value=result.value,
                reason=getattr(result, "reason", None),
            )
        except Exception as exc:
            return RagasMetricResult("context_precision", "error", error=str(exc))

    async def evaluate_context_recall(
        self, *, question: str, reference: str, contexts: list[str]
    ) -> RagasMetricResult:
        if not self._available or self._collections is None:
            return RagasMetricResult("context_recall", "skipped_no_credentials")
        try:
            scorer = self._collections.ContextRecall(llm=self._llm)
            result = await scorer.ascore(
                user_input=question, retrieved_contexts=contexts, reference=reference
            )
            return RagasMetricResult(
                "context_recall",
                "computed",
                value=result.value,
                reason=getattr(result, "reason", None),
            )
        except Exception as exc:
            return RagasMetricResult("context_recall", "error", error=str(exc))

    async def evaluate_answer_relevancy(self, *, question: str, answer: str) -> RagasMetricResult:
        if not self._available or self._collections is None:
            return RagasMetricResult("answer_relevancy", "skipped_no_credentials")
        try:
            scorer = self._collections.AnswerRelevancy(llm=self._llm, embeddings=self._embeddings)
            result = await scorer.ascore(user_input=question, response=answer)
            return RagasMetricResult(
                "answer_relevancy",
                "computed",
                value=result.value,
                reason=getattr(result, "reason", None),
            )
        except Exception as exc:
            return RagasMetricResult("answer_relevancy", "error", error=str(exc))

    async def evaluate_factual_correctness(
        self, *, answer: str, reference: str
    ) -> RagasMetricResult:
        if not self._available or self._collections is None:
            return RagasMetricResult("factual_correctness", "skipped_no_credentials")
        try:
            scorer = self._collections.FactualCorrectness(llm=self._llm)
            result = await scorer.ascore(response=answer, reference=reference)
            return RagasMetricResult(
                "factual_correctness",
                "computed",
                value=result.value,
                reason=getattr(result, "reason", None),
            )
        except Exception as exc:
            return RagasMetricResult("factual_correctness", "error", error=str(exc))

    async def evaluate_all(
        self, *, question: str, answer: str, contexts: list[str], reference: str
    ) -> list[RagasMetricResult]:
        return [
            await self.evaluate_faithfulness(question=question, answer=answer, contexts=contexts),
            await self.evaluate_context_precision(
                question=question, reference=reference, contexts=contexts
            ),
            await self.evaluate_context_recall(
                question=question, reference=reference, contexts=contexts
            ),
            await self.evaluate_answer_relevancy(question=question, answer=answer),
            await self.evaluate_factual_correctness(answer=answer, reference=reference),
        ]
