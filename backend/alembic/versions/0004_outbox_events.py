"""outbox events and live evaluation support

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-11 10:00:34.849689

Adds OutboxEvent (Phase 5's transactional outbox, ADR 0005) and extends
EvaluationRun/RagRequest to support evaluating a live request rather than
only a golden-dataset case - see the note in models.py.

Existing rows get explicit server defaults for the two new NOT NULL
columns (`evaluator_version` on evaluation_runs, `retrieved_chunk_ids` on
rag_requests) so this applies cleanly to a database that already has
Phase 3/4 data in it, not just an empty one.

NOTE: autogenerate also proposed dropping and recreating
`ix_document_chunks_embedding_hnsw` and `ix_document_chunks_text_fts` -
both are false positives, same cause as migrations 0002/0003's note.
Removed from this migration; untouched.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FK_NAME = "fk_evaluation_runs_rag_request_id"


def upgrade() -> None:
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("rag_request_id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["rag_request_id"], ["rag_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_outbox_events_rag_request_id", "outbox_events", ["rag_request_id"])
    op.create_index("ix_outbox_events_status", "outbox_events", ["status"])

    op.add_column("evaluation_runs", sa.Column("rag_request_id", sa.UUID(), nullable=True))
    op.add_column(
        "evaluation_runs",
        sa.Column("evaluator_version", sa.String(), nullable=False, server_default="v1"),
    )
    op.alter_column("evaluation_runs", "dataset_version", existing_type=sa.VARCHAR(), nullable=True)
    op.alter_column("evaluation_runs", "case_id", existing_type=sa.VARCHAR(), nullable=True)
    op.alter_column(
        "evaluation_runs", "expected_response_status", existing_type=sa.VARCHAR(), nullable=True
    )
    op.create_index("ix_evaluation_runs_rag_request_id", "evaluation_runs", ["rag_request_id"])
    op.create_unique_constraint(
        "uq_rag_request_evaluator_version",
        "evaluation_runs",
        ["rag_request_id", "evaluator_version"],
    )
    op.create_foreign_key(
        _FK_NAME, "evaluation_runs", "rag_requests", ["rag_request_id"], ["id"], ondelete="CASCADE"
    )

    op.add_column(
        "rag_requests",
        sa.Column(
            "retrieved_chunk_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
    )


def downgrade() -> None:
    op.drop_column("rag_requests", "retrieved_chunk_ids")
    op.drop_constraint(_FK_NAME, "evaluation_runs", type_="foreignkey")
    op.drop_constraint("uq_rag_request_evaluator_version", "evaluation_runs", type_="unique")
    op.drop_index("ix_evaluation_runs_rag_request_id", table_name="evaluation_runs")
    op.alter_column(
        "evaluation_runs", "expected_response_status", existing_type=sa.VARCHAR(), nullable=False
    )
    op.alter_column("evaluation_runs", "case_id", existing_type=sa.VARCHAR(), nullable=False)
    op.alter_column(
        "evaluation_runs", "dataset_version", existing_type=sa.VARCHAR(), nullable=False
    )
    op.drop_column("evaluation_runs", "evaluator_version")
    op.drop_column("evaluation_runs", "rag_request_id")
    op.drop_index("ix_outbox_events_status", table_name="outbox_events")
    op.drop_index("ix_outbox_events_rag_request_id", table_name="outbox_events")
    op.drop_table("outbox_events")
