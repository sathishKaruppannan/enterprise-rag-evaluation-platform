from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import rag

api_router = APIRouter()
api_router.include_router(rag.router)
