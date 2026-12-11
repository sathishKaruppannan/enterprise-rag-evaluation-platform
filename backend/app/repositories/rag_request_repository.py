from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.database.models import RagRequestORM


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
