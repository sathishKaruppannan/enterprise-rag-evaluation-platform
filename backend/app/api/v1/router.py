from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import documents, rag

api_router = APIRouter()
api_router.include_router(rag.router)
api_router.include_router(documents.router)
