"""rag_requests human review

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-11 21:37:35.125497

Adds `reviewed_at`/`reviewed_by` to `rag_requests` for Phase 7's Human
Review dashboard page - a free-text reviewer label, not a real
authenticated user (full identity/RBAC is Phase 8).

NOTE: autogenerate also proposed dropping and recreating
`ix_document_chunks_embedding_hnsw` and `ix_document_chunks_text_fts` -
both are false positives, same cause as every prior migration's note.
Removed from this migration; untouched.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "rag_requests", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("rag_requests", sa.Column("reviewed_by", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("rag_requests", "reviewed_by")
    op.drop_column("rag_requests", "reviewed_at")
