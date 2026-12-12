from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import documents, evaluations, experiments, rag

api_router = APIRouter()
api_router.include_router(rag.router)
api_router.include_router(documents.router)
api_router.include_router(evaluations.router)
api_router.include_router(experiments.router)
