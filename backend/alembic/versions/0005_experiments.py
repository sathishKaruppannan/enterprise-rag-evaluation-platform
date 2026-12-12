"""experiments

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-11 16:15:23.804773

Adds `experiments` (Phase 6) and a nullable `evaluation_runs.experiment_id`
FK tagging which experiment (if any) produced a given batch run - NULL for
plain Phase 3 batches and Phase 5 live-request evaluations.

NOTE: autogenerate also proposed dropping and recreating
`ix_document_chunks_embedding_hnsw` and `ix_document_chunks_text_fts` -
both are false positives, same cause as migrations 0002/0003/0004's note
(raw `op.execute()` indexes aren't visible to ORM-metadata diffing).
Removed from this migration; untouched.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FK_NAME = "fk_evaluation_runs_experiment_id"


def upgrade() -> None:
    op.create_table(
        "experiments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("dataset_version", sa.String(), nullable=False),
        sa.Column("split", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("batch_id", sa.UUID(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    op.add_column("evaluation_runs", sa.Column("experiment_id", sa.UUID(), nullable=True))
    op.create_index(
        "ix_evaluation_runs_experiment_id", "evaluation_runs", ["experiment_id"], unique=False
    )
    op.create_foreign_key(
        _FK_NAME, "evaluation_runs", "experiments", ["experiment_id"], ["id"], ondelete="CASCADE"
    )


def downgrade() -> None:
    op.drop_constraint(_FK_NAME, "evaluation_runs", type_="foreignkey")
    op.drop_index("ix_evaluation_runs_experiment_id", table_name="evaluation_runs")
    op.drop_column("evaluation_runs", "experiment_id")
    op.drop_table("experiments")
