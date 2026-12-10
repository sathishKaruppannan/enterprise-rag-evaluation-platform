"""evaluation runs and scores

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09 16:07:33.360743

Adds EvaluationRun -> EvaluationScore (Phase 3). The golden dataset itself
is file-based (`data/datasets/*.json`), not a table - see the note in
`app/database/models.py`.

NOTE: autogenerate also proposed dropping and recreating
`ix_document_chunks_embedding_hnsw` and `ix_document_chunks_text_fts` -
both are false positives (Alembic's autogenerate diffs ORM-declared
`Index` objects against reflected DB indexes, but these two were created
via raw `op.execute()` in migration 0001, specifically because pgvector's
HNSW operator class and a `to_tsvector(...)` expression index aren't
expressible as plain SQLAlchemy `Index(...)` declarations - so autogenerate
sees them as absent from the metadata and proposes dropping the real ones).
Removed from this migration; they are untouched.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("batch_id", sa.UUID(), nullable=False),
        sa.Column("dataset_version", sa.String(), nullable=False),
        sa.Column("case_id", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("generated_answer", sa.Text(), nullable=False),
        sa.Column("response_status", sa.String(), nullable=False),
        sa.Column("expected_response_status", sa.String(), nullable=False),
        sa.Column(
            "retrieved_document_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("citation_chunk_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("llm_model", sa.String(), nullable=False),
        sa.Column("embedding_model", sa.String(), nullable=False),
        sa.Column("ragas_mode", sa.String(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "completed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_evaluation_runs_batch_id"), "evaluation_runs", ["batch_id"], unique=False
    )
    op.create_table(
        "evaluation_scores",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("evaluation_run_id", sa.UUID(), nullable=False),
        sa.Column("metric_name", sa.String(), nullable=False),
        sa.Column("metric_family", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["evaluation_run_id"], ["evaluation_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("evaluation_run_id", "metric_name", name="uq_evaluation_run_metric"),
    )


def downgrade() -> None:
    op.drop_table("evaluation_scores")
    op.drop_index(op.f("ix_evaluation_runs_batch_id"), table_name="evaluation_runs")
    op.drop_table("evaluation_runs")
