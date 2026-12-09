#!/usr/bin/env python3
"""Ingest the synthetic policy corpus into PostgreSQL.

Idempotent: re-running after no file changes reports "unchanged" for every
document and makes no writes - see `app.services.document_service`.

Usage (from backend/):
    uv run python ../scripts/ingest_documents.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.database.session import create_db_engine, create_session_factory  # noqa: E402
from app.providers.mock_provider import MockEmbeddingProvider  # noqa: E402
from app.services.document_service import DocumentIngestionService  # noqa: E402


def main() -> int:
    settings = get_settings()

    if settings.openai_api_key:
        from openai import OpenAI

        from app.providers.openai_provider import OpenAIEmbeddingProvider

        embedding_provider = OpenAIEmbeddingProvider(
            OpenAI(api_key=settings.openai_api_key), settings.embedding_model
        )
        print(f"Using live OpenAI embeddings ({settings.embedding_model}).")
    else:
        embedding_provider = MockEmbeddingProvider(dim=settings.embedding_dimension)
        print("OPENAI_API_KEY not set - using deterministic mock embeddings (not live).")

    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)

    with session_factory() as session:
        service = DocumentIngestionService(session, embedding_provider)
        results = service.ingest_directory(settings.policies_dir)
        session.commit()

    created = sum(1 for r in results if r.status == "created")
    updated = sum(1 for r in results if r.status == "updated")
    unchanged = sum(1 for r in results if r.status == "unchanged")

    for r in results:
        print(f"  {r.document_id} v{r.policy_version}: {r.status} ({r.chunk_count} chunks)")
    print(f"\n{len(results)} files processed: {created} created, {updated} updated, {unchanged} unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
