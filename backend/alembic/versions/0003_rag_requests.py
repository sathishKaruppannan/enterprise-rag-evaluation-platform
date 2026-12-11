"""rag requests

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11 09:08:54.131935

Adds RagRequest (Phase 4): one row per `/rag/ask` call with timing, token
usage, cost estimate, and external trace id - folds the conceptual ER
diagram's RetrievedChunks/GeneratedResponses/RequestTraces into this one
row, same simplification pattern as EvaluationRun (see models.py).

NOTE: autogenerate also proposed dropping and recreating
`ix_document_chunks_embedding_hnsw` and `ix_document_chunks_text_fts` -
both are false positives, same cause as migration 0002's note (they were
created via raw `op.execute()` in migration 0001, so autogenerate can't
see them in the ORM metadata). Removed from this migration; untouched.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rag_requests",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("requires_human_review", sa.Boolean(), nullable=False),
        sa.Column("retrieval_mode", sa.String(), nullable=False),
        sa.Column("llm_model", sa.String(), nullable=False),
        sa.Column("embedding_model", sa.String(), nullable=False),
        sa.Column(
            "retrieved_document_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("citation_chunk_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=True),
        sa.Column("retrieval_duration_ms", sa.Float(), nullable=False),
        sa.Column("generation_duration_ms", sa.Float(), nullable=False),
        sa.Column("total_duration_ms", sa.Float(), nullable=False),
        sa.Column("observability_provider", sa.String(), nullable=False),
        sa.Column("external_trace_id", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("rag_requests")
