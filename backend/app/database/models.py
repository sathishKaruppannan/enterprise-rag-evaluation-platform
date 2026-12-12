"""SQLAlchemy ORM models for the persistent schema (spec §8,
`docs/architecture/er-diagram.md`).

Scoped to what each phase that's landed actually needs:
- Phase 2 (document management + retrieval): `Document` -> `DocumentVersion`
  -> `DocumentChunk`. `Embeddings` is collapsed into a column on
  `DocumentChunk` rather than a separate 1:1 table.
- Phase 3 (evaluation): `EvaluationRun` -> `EvaluationScore`. The golden
  dataset itself is NOT a table here (no `EvaluationDataset`/
  `DatasetVersion`/`EvaluationCase`) - it's file-based
  (`data/datasets/*.json`, loaded via `app/evaluation/datasets/loader.py`),
  like the policy corpus; only what actually happened when it was run is
  persisted. A DB-backed dataset becomes worthwhile when Phase 7 needs a UI
  to edit cases live, not before.
- Phase 4 (observability): `RagRequest` - one row per `/rag/ask` call,
  with timing, token usage, cost estimate, and the external trace id
  (if any observability provider was enabled). `RetrievedChunks`/
  `GeneratedResponses`/`RequestTraces` from the conceptual ER diagram are
  folded into this single row rather than separate tables, same pattern
  as `EvaluationRun` - nothing yet queries into them independently.
- Phase 5 (async evaluation): `OutboxEvent` - the transactional-outbox
  row written in the same commit as a `RagRequest` (ADR 0005), relayed
  to Celery on a schedule rather than published inline from the request
  path. `EvaluationRun` gained a nullable `rag_request_id` FK and made
  `dataset_version`/`case_id`/`expected_response_status` nullable, since
  a live-request evaluation (triggered by the outbox) has no golden-
  dataset case to reference the way a Phase 3 batch run does.
- Phase 6 (experimentation and regression): `Experiment` - a named RAG
  configuration (an override dict of `Settings` fields such as
  `retrieval_top_k`) run once against a golden-dataset split. Its results
  are ordinary `EvaluationRun`/`EvaluationScore` rows, tagged via a new
  nullable `EvaluationRun.experiment_id` FK rather than a parallel
  results schema - comparing two experiments is just aggregating two
  sets of already-shaped rows (`app/evaluation/experiments/comparison.py`).
- Phase 7 (frontend dashboard): `RagRequest` gained `reviewed_at`/
  `reviewed_by` for the Human Review page - a free-text label, not a real
  authenticated user (full identity/RBAC is Phase 8). The golden dataset
  stays file-based as noted above; the dashboard's Dataset Management
  page is read-only for this phase, not the live-editing UI that would
  have justified moving it into the database.

`HumanFeedback`, `AuditLog`, etc. are added in the phase that actually
uses them (8), not speculatively now; an unused table is dead weight,
not architecture.
"""

from __future__ import annotations

import uuid
from datetime import date as date_type
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

EMBEDDING_DIMENSION = 1536  # must match Settings.embedding_dimension and the migration


class DocumentORM(Base):
    __tablename__ = "documents"

    document_id: Mapped[str] = mapped_column(String, primary_key=True)
    policy_category: Mapped[str] = mapped_column(String, nullable=False)
    first_ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    versions: Mapped[list[DocumentVersionORM]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentVersionORM(Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "policy_version", name="uq_document_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.document_id", ondelete="CASCADE"), nullable=False
    )
    policy_version: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    effective_date: Mapped[date_type] = mapped_column(Date, nullable=False)
    expiration_date: Mapped[date_type | None] = mapped_column(Date, nullable=True)
    lending_partner: Mapped[str | None] = mapped_column(String, nullable=True)
    access_classification: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    is_deactivated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_filename: Mapped[str] = mapped_column(String, nullable=False)
    content_hash: Mapped[str] = mapped_column(String, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    document: Mapped[DocumentORM] = relationship(back_populates="versions")
    chunks: Mapped[list[DocumentChunkORM]] = relationship(
        back_populates="version",
        cascade="all, delete-orphan",
        order_by="DocumentChunkORM.chunk_index",
    )


class DocumentChunkORM(Base):
    __tablename__ = "document_chunks"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(EMBEDDING_DIMENSION), nullable=True
    )
    embedding_model: Mapped[str | None] = mapped_column(String, nullable=True)

    version: Mapped[DocumentVersionORM] = relationship(back_populates="chunks")


class EvaluationRunORM(Base):
    """One execution of either a golden-dataset case (Phase 3) or a live
    `RagRequest` (Phase 5, `rag_request_id` set) against the RAG pipeline:
    the question asked, what came back, and the context needed to
    independently re-verify the scores (`EvaluationScoreORM`) later.
    """

    __tablename__ = "evaluation_runs"
    __table_args__ = (
        # Postgres unique constraints treat NULL as distinct from every
        # other NULL, so this only actually constrains rows where
        # rag_request_id is set (live-request evaluations) - golden-
        # dataset runs (rag_request_id always NULL) are unaffected. This
        # is the idempotency key: redelivering the same Celery task for
        # an already-scored request must not create a duplicate run.
        UniqueConstraint(
            "rag_request_id", "evaluator_version", name="uq_rag_request_evaluator_version"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    # Golden-dataset batch runs (Phase 3) set these; a live-request
    # evaluation (Phase 5, triggered by the outbox) has none of them -
    # there's no dataset case, just an already-answered RagRequest.
    dataset_version: Mapped[str | None] = mapped_column(String, nullable=True)
    case_id: Mapped[str | None] = mapped_column(String, nullable=True)
    expected_response_status: Mapped[str | None] = mapped_column(String, nullable=True)
    rag_request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("rag_requests.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # Set when this run is part of a Phase 6 experiment (a golden-dataset
    # batch run under a specific config override) rather than a plain
    # Phase 3 batch or a Phase 5 live-request evaluation - both of those
    # leave this NULL.
    experiment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("experiments.id", ondelete="CASCADE"), nullable=True, index=True
    )
    category: Mapped[str] = mapped_column(String, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    generated_answer: Mapped[str] = mapped_column(Text, nullable=False)
    response_status: Mapped[str] = mapped_column(String, nullable=False)
    retrieved_document_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    citation_chunk_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    llm_model: Mapped[str] = mapped_column(String, nullable=False)
    embedding_model: Mapped[str] = mapped_column(String, nullable=False)
    evaluator_version: Mapped[str] = mapped_column(String, nullable=False, default="v1")
    ragas_mode: Mapped[str] = mapped_column(
        String, nullable=False
    )  # "live" | "skipped_no_credentials"
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    scores: Mapped[list[EvaluationScoreORM]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    experiment: Mapped[ExperimentORM | None] = relationship(back_populates="runs")


class EvaluationScoreORM(Base):
    __tablename__ = "evaluation_scores"
    __table_args__ = (
        UniqueConstraint("evaluation_run_id", "metric_name", name="uq_evaluation_run_metric"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evaluation_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False
    )
    metric_name: Mapped[str] = mapped_column(String, nullable=False)
    metric_family: Mapped[str] = mapped_column(String, nullable=False)  # "deterministic" | "ragas"
    status: Mapped[str] = mapped_column(String, nullable=False)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    run: Mapped[EvaluationRunORM] = relationship(back_populates="scores")


class ExperimentORM(Base):
    """A named RAG configuration (Phase 6) run once against a golden-
    dataset split. `config` stores only the `Settings` fields actually
    overridden (e.g. `{"retrieval_top_k": 10}`) - everything else comes
    from the application's normal defaults, so a row never goes stale
    just because an unrelated default changed elsewhere.

    One experiment = at most one run (`status` moves pending -> running ->
    completed/failed; re-running requires creating a new experiment row) -
    simpler than supporting an experiment/run 1:N history before anything
    actually needs it.
    """

    __tablename__ = "experiments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    config: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    dataset_version: Mapped[str] = mapped_column(String, nullable=False)
    split: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    batch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    runs: Mapped[list[EvaluationRunORM]] = relationship(back_populates="experiment")


class RagRequestORM(Base):
    __tablename__ = "rag_requests"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, nullable=False)
    retrieval_mode: Mapped[str] = mapped_column(String, nullable=False)
    llm_model: Mapped[str] = mapped_column(String, nullable=False)
    embedding_model: Mapped[str] = mapped_column(String, nullable=False)
    retrieved_document_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    # Chunk-level ids (not just document ids) so Phase 5's async
    # evaluation worker can re-fetch the exact chunk text later via
    # `document_chunks` for RAGAS's `retrieved_contexts` - the chunk row
    # is immutable once ingested, so this stays accurate even if the
    # document is later reindexed or superseded.
    retrieved_chunk_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    citation_chunk_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    retrieval_duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    generation_duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    total_duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    observability_provider: Mapped[str] = mapped_column(String, nullable=False)
    external_trace_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Phase 7's Human Review page: a free-text reviewer label, not a real
    # authenticated user - full identity/RBAC is Phase 8. `reviewed_at`
    # set means "a human looked at this," nothing stronger.
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String, nullable=True)

    outbox_events: Mapped[list[OutboxEventORM]] = relationship(
        back_populates="rag_request", cascade="all, delete-orphan"
    )


class OutboxEventORM(Base):
    """The transactional outbox (ADR 0005): written in the same commit as
    the `RagRequest` it describes, so a crash between that commit and
    publishing to Celery can never lose the evaluation job - the relay
    (`app/workers/outbox_relay.py`, run on a schedule by Celery Beat)
    finds anything still `pending` and publishes it, whenever it next runs.
    """

    __tablename__ = "outbox_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rag_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("rag_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String, nullable=False, default="evaluate_rag_request")
    # "pending" (written, not yet handed to Celery) -> "queued" (relay
    # published it) -> "completed" | "failed" (set by the task itself,
    # after bounded retries are exhausted for "failed").
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    rag_request: Mapped[RagRequestORM] = relationship(back_populates="outbox_events")
