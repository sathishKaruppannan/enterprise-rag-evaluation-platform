from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import datasets, documents, evaluations, experiments, rag, rag_requests

api_router = APIRouter()
api_router.include_router(rag.router)
api_router.include_router(rag_requests.router)
api_router.include_router(documents.router)
api_router.include_router(evaluations.router)
api_router.include_router(experiments.router)
api_router.include_router(datasets.router)
