from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database.models import EvaluationRunORM


@dataclass(frozen=True)
class BatchSummary:
    batch_id: uuid.UUID
    dataset_version: str
    cases_run: int
    started_at: datetime


def list_batches(session: Session) -> list[BatchSummary]:
    """Golden-dataset batches only (Phase 3) - a Phase 5 live-request
    evaluation (`rag_request_id` set, `dataset_version` NULL) is a single
    one-off run against a real user question, not a dataset "batch", and
    has no place in this listing.
    """
    rows = session.execute(
        select(
            EvaluationRunORM.batch_id,
            EvaluationRunORM.dataset_version,
            func.count(EvaluationRunORM.id),
            func.min(EvaluationRunORM.started_at),
        )
        .where(EvaluationRunORM.rag_request_id.is_(None))
        .group_by(EvaluationRunORM.batch_id, EvaluationRunORM.dataset_version)
        .order_by(func.min(EvaluationRunORM.started_at).desc())
    ).all()
    return [
        BatchSummary(
            batch_id=batch_id, dataset_version=version, cases_run=count, started_at=started_at
        )
        for batch_id, version, count, started_at in rows
    ]


def get_batch_results(session: Session, batch_id: uuid.UUID) -> list[EvaluationRunORM]:
    return list(
        session.scalars(
            select(EvaluationRunORM)
            .where(EvaluationRunORM.batch_id == batch_id)
            .options(selectinload(EvaluationRunORM.scores))
            .order_by(EvaluationRunORM.case_id)
        )
    )
