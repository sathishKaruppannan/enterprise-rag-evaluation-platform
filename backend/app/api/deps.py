from __future__ import annotations

from fastapi import Request

from app.services.rag_service import RagService


def get_rag_service(request: Request) -> RagService:
    return request.app.state.rag_service
