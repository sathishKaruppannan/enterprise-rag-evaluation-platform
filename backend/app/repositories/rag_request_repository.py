from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.database.models import RagRequestORM


def _apply_filters(
    query: Select[Any],
    *,
    status: str | None,
    requires_human_review: bool | None,
    unreviewed_only: bool,
) -> Select[Any]:
    if status is not None:
        query = query.where(RagRequestORM.status == status)
    if requires_human_review is not None:
        query = query.where(RagRequestORM.requires_human_review == requires_human_review)
    if unreviewed_only:
        query = query.where(RagRequestORM.reviewed_at.is_(None))
    return query


def create_rag_request(session: Session, *, request_id: uuid.UUID, **kwargs: Any) -> RagRequestORM:
    """`request_id` is `RagAskResponse.request_id` - reused as the primary
    key here (not a fresh id) so the API response, this row, and the
    observability trace's correlation id are all the same identifier.
    """
    request = RagRequestORM(id=request_id, **kwargs)
    session.add(request)
    session.flush()
    return request


def set_external_trace_id(session: Session, *, request_id: uuid.UUID, trace_id: str) -> None:
    request = session.get(RagRequestORM, request_id)
    if request is not None:
        request.external_trace_id = trace_id
        session.flush()


def get_rag_request(session: Session, request_id: uuid.UUID) -> RagRequestORM | None:
    return session.get(RagRequestORM, request_id)


def list_rag_requests(
    session: Session,
    *,
    status: str | None = None,
    requires_human_review: bool | None = None,
    unreviewed_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[RagRequestORM]:
    """Phase 7's Trace Explorer and Human Review pages. `unreviewed_only`
    is separate from `requires_human_review` - a request can need review
    and later get reviewed, at which point it should drop out of the
    Human Review queue (`reviewed_at IS NULL`) but still be findable in
    the Trace Explorer either way.
    """
    query = _apply_filters(
        select(RagRequestORM).order_by(RagRequestORM.created_at.desc()),
        status=status,
        requires_human_review=requires_human_review,
        unreviewed_only=unreviewed_only,
    )
    query = query.limit(limit).offset(offset)
    return list(session.scalars(query))


def count_rag_requests(
    session: Session,
    *,
    status: str | None = None,
    requires_human_review: bool | None = None,
    unreviewed_only: bool = False,
) -> int:
    query = _apply_filters(
        select(func.count()).select_from(RagRequestORM),
        status=status,
        requires_human_review=requires_human_review,
        unreviewed_only=unreviewed_only,
    )
    return session.scalar(query) or 0


def mark_reviewed(
    session: Session, *, request_id: uuid.UUID, reviewed_by: str
) -> RagRequestORM | None:
    request = session.get(RagRequestORM, request_id)
    if request is not None:
        request.reviewed_at = datetime.now(UTC)
        request.reviewed_by = reviewed_by
        session.flush()
    return request
