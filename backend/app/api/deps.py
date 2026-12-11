from __future__ import annotations

from collections.abc import Generator

from fastapi import Request
from sqlalchemy.orm import Session

from app.observability.base import ObservabilityProvider
from app.services.rag_service import RagService


def get_rag_service(request: Request) -> RagService:
    return request.app.state.rag_service


def get_observability_provider(request: Request) -> ObservabilityProvider:
    return request.app.state.observability_provider


def get_db_session(request: Request) -> Generator[Session, None, None]:
    session_factory = request.app.state.db_session_factory
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
