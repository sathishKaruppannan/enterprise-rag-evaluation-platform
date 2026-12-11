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

`Experiment`, `HumanFeedback`, `AuditLog`, etc. are added in the phase
that actually uses them (6/8), not speculatively now; an unused table is
dead weight, not architecture.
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
    """One execution of one golden-dataset case against the live RAG
    pipeline: the question asked, what came back, and the context needed
    to independently re-verify the scores (`EvaluationScoreORM`) later.
    """

    __tablename__ = "evaluation_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    dataset_version: Mapped[str] = mapped_column(String, nullable=False)
    case_id: Mapped[str] = mapped_column(String, nullable=False)
    category: Mapped[str] = mapped_column(String, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    generated_answer: Mapped[str] = mapped_column(Text, nullable=False)
    response_status: Mapped[str] = mapped_column(String, nullable=False)
    expected_response_status: Mapped[str] = mapped_column(String, nullable=False)
    retrieved_document_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    citation_chunk_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    llm_model: Mapped[str] = mapped_column(String, nullable=False)
    embedding_model: Mapped[str] = mapped_column(String, nullable=False)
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
