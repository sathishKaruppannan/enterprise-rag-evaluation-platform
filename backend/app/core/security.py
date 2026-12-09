"""Phase 1 auth stub: a single shared API key checked on every /api/v1/rag
route. This is intentionally minimal - RBAC (Administrator/AI Engineer/
Business User/Reviewer per spec FR-12) and full guardrails land in Phase 8.
Security is still not deferred entirely: every endpoint added from Phase 1
onward sits behind this check, per CLAUDE.md rule 18.
"""

from __future__ import annotations

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.core.config import Settings, get_settings

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(
    provided_key: str | None = Security(_api_key_header),
    settings: Settings = Depends(get_settings),
) -> None:
    if not provided_key or provided_key != settings.rag_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid API key",
        )
