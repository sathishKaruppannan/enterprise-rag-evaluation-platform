from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database.models import EvaluationRunORM, ExperimentORM


def create_experiment(
    session: Session,
    *,
    name: str,
    description: str | None,
    config: dict[str, object],
    dataset_version: str,
    split: str | None,
) -> ExperimentORM:
    experiment = ExperimentORM(
        id=uuid.uuid4(),
        name=name,
        description=description,
        config=config,
        dataset_version=dataset_version,
        split=split,
        status="pending",
    )
    session.add(experiment)
    session.flush()
    return experiment


def get_experiment(session: Session, experiment_id: uuid.UUID) -> ExperimentORM | None:
    return session.get(ExperimentORM, experiment_id)


def list_experiments(session: Session) -> list[ExperimentORM]:
    return list(session.scalars(select(ExperimentORM).order_by(ExperimentORM.created_at.desc())))


def get_experiment_runs(session: Session, experiment_id: uuid.UUID) -> list[EvaluationRunORM]:
    return list(
        session.scalars(
            select(EvaluationRunORM)
            .where(EvaluationRunORM.experiment_id == experiment_id)
            .options(selectinload(EvaluationRunORM.scores))
            .order_by(EvaluationRunORM.case_id)
        )
    )
