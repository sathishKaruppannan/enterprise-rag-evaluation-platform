"""SQLAlchemy ORM models for the persistent document/chunk schema (spec §8,
`docs/architecture/er-diagram.md`).

Deliberately scoped to what Phase 2 (document management + retrieval)
needs: `Document` -> `DocumentVersion` -> `DocumentChunk`. The ER diagram
also sketches `RagRequest`, `EvaluationRun`, `Experiment`, `HumanFeedback`,
`AuditLog`, etc. - those are added in the phase that actually uses them
(Phase 3/5/6/8), not speculatively now; an unused table is dead weight, not
architecture. `Embeddings` is collapsed into a column on `DocumentChunk`
rather than a separate 1:1 table, a deliberate simplification over the
conceptual ER diagram.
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
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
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
