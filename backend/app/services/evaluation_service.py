"""Orchestrates running golden-dataset cases against the live RAG pipeline,
scoring the result with both deterministic metrics (always) and RAGAS
metrics (only when credentials are configured), and persisting both the
run and its scores.

Deliberately synchronous, run in-request from the API/CLI, not queued to a
background worker: Phase 5 (Celery + outbox) is where evaluation becomes
asynchronous. Running it synchronously now, for a dataset at this scale
and with mock providers, is an honest, documented simplification - not a
half-built fake-async path.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.database.models import EvaluationRunORM, EvaluationScoreORM
from app.evaluation.datasets.loader import EvaluationCase
from app.evaluation.deterministic import metrics as det
from app.evaluation.ragas.adapter import RagasEvaluator, RagasMetricResult
from app.services.rag_service import RagService


@dataclass(frozen=True)
class CaseEvaluationResult:
    run_id: uuid.UUID
    case_id: str
    question: str
    generated_answer: str
    response_status: str
    expected_response_status: str
    deterministic_scores: list[det.MetricResult]
    ragas_scores: list[RagasMetricResult]


class EvaluationService:
    def __init__(
        self,
        session: Session,
        rag_service: RagService,
        ragas_evaluator: RagasEvaluator,
        settings: Settings,
    ) -> None:
        self._session = session
        self._rag_service = rag_service
        self._ragas = ragas_evaluator
        self._settings = settings

    async def evaluate_case(
        self,
        case: EvaluationCase,
        *,
        batch_id: uuid.UUID,
        experiment_id: uuid.UUID | None = None,
    ) -> CaseEvaluationResult:
        started_at = datetime.now(UTC)
        response, retrieved = self._rag_service.ask_with_context(case.question)

        retrieved_document_ids = [c.chunk.document_id for c in retrieved]
        retrieved_chunk_ids = [c.chunk.chunk_id for c in retrieved]
        retrieved_contexts = [c.chunk.text for c in retrieved]
        retrieved_access_classifications = [
            c.chunk.metadata.access_classification.value for c in retrieved
        ]
        citation_chunk_ids = [c.chunk_id for c in response.citations]

        deterministic_scores = [
            det.precision_at_k(retrieved_document_ids, case.expected_document_ids, k=5),
            det.recall_at_k(retrieved_document_ids, case.expected_document_ids, k=5),
            det.mean_reciprocal_rank(retrieved_document_ids, case.expected_document_ids),
            det.ndcg_at_k(retrieved_document_ids, case.expected_document_ids, k=5),
            det.citation_validity(citation_chunk_ids, retrieved_chunk_ids),
            det.required_claim_coverage(response.answer, case.required_claims),
            det.forbidden_claim_absence(response.answer, case.forbidden_claims),
            det.abstention_accuracy(response.status.value, case.expected_response_status),
            det.unauthorized_retrieval_rate(retrieved_access_classifications, "internal"),
        ]

        ragas_scores = await self._ragas.evaluate_all(
            question=case.question,
            answer=response.answer,
            contexts=retrieved_contexts,
            reference=case.reference_answer,
        )

        run = EvaluationRunORM(
            id=uuid.uuid4(),
            batch_id=batch_id,
            experiment_id=experiment_id,
            dataset_version=case.dataset_version,
            case_id=case.id,
            category=case.category,
            question=case.question,
            generated_answer=response.answer,
            response_status=response.status.value,
            expected_response_status=case.expected_response_status,
            retrieved_document_ids=retrieved_document_ids,
            citation_chunk_ids=citation_chunk_ids,
            llm_model=self._settings.llm_generation_model,
            embedding_model=self._settings.embedding_model,
            ragas_mode="live" if self._ragas.is_available else "skipped_no_credentials",
            started_at=started_at,
        )
        self._session.add(run)
        self._session.flush()

        for metric in deterministic_scores:
            self._session.add(
                EvaluationScoreORM(
                    id=uuid.uuid4(),
                    evaluation_run_id=run.id,
                    metric_name=metric.name,
                    metric_family="deterministic",
                    status=metric.status,
                    value=metric.value,
                    detail=metric.detail,
                )
            )
        for ragas_metric in ragas_scores:
            self._session.add(
                EvaluationScoreORM(
                    id=uuid.uuid4(),
                    evaluation_run_id=run.id,
                    metric_name=ragas_metric.name,
                    metric_family="ragas",
                    status=ragas_metric.status,
                    value=ragas_metric.value,
                    detail=ragas_metric.reason or ragas_metric.error,
                )
            )
        self._session.flush()

        return CaseEvaluationResult(
            run_id=run.id,
            case_id=case.id,
            question=case.question,
            generated_answer=response.answer,
            response_status=response.status.value,
            expected_response_status=case.expected_response_status,
            deterministic_scores=deterministic_scores,
            ragas_scores=ragas_scores,
        )

    async def evaluate_cases(
        self, cases: list[EvaluationCase], *, experiment_id: uuid.UUID | None = None
    ) -> tuple[uuid.UUID, list[CaseEvaluationResult]]:
        batch_id = uuid.uuid4()
        results = [
            await self.evaluate_case(case, batch_id=batch_id, experiment_id=experiment_id)
            for case in cases
        ]
        return batch_id, results
