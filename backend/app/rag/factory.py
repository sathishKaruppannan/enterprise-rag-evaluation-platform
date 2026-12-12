"""Builds embedding/LLM providers and a retriever from `Settings`.

Extracted from `app/main.py` in Phase 6: the experiment runner
(`app/services/experiment_service.py`) needs to build a *second*,
differently-configured `RagService` per experiment (e.g. a different
`retrieval_top_k` or `retrieval_mode`) without duplicating this
provider/retriever selection logic - the same construction code now backs
both the app's single startup-time `RagService` and every experiment run.
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.providers.base import EmbeddingProvider, LLMProvider
from app.providers.mock_provider import MockEmbeddingProvider, MockLLMProvider
from app.rag.retrieval.base import Retriever
from app.rag.retrieval.in_memory import InMemoryRetriever
from app.rag.retrieval.pgvector_retriever import PgVectorHybridRetriever

logger = logging.getLogger(__name__)


def build_providers(settings: Settings) -> tuple[EmbeddingProvider, LLMProvider]:
    mode = settings.provider_mode
    if mode == "mock":
        logger.info("PROVIDER_MODE=mock - using deterministic, network-free providers.")
        return MockEmbeddingProvider(dim=settings.embedding_dimension), MockLLMProvider()

    if mode == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("PROVIDER_MODE=openai but OPENAI_API_KEY is not set")
        return _openai_providers(settings)

    if mode != "auto":
        raise RuntimeError(f"Unknown PROVIDER_MODE: {mode!r}")

    if settings.openai_api_key:
        return _openai_providers(settings)

    logger.warning(
        "OPENAI_API_KEY not set - falling back to mock providers. "
        "Responses are NOT live LLM output; see CLAUDE.md on mocked vs. live evidence."
    )
    return MockEmbeddingProvider(dim=settings.embedding_dimension), MockLLMProvider()


def _openai_providers(settings: Settings) -> tuple[EmbeddingProvider, LLMProvider]:
    from openai import OpenAI

    from app.providers.openai_provider import OpenAIChatProvider, OpenAIEmbeddingProvider

    client = OpenAI(api_key=settings.openai_api_key)
    logger.info(
        "Using live OpenAI providers (embedding=%s, llm=%s)",
        settings.embedding_model,
        settings.llm_generation_model,
    )
    return (
        OpenAIEmbeddingProvider(client, settings.embedding_model),
        OpenAIChatProvider(client, settings.llm_generation_model),
    )


def build_retriever(
    settings: Settings,
    embedding_provider: EmbeddingProvider,
    session_factory: sessionmaker[Session],
) -> Retriever:
    if settings.retrieval_mode == "in_memory":
        retriever = InMemoryRetriever(embedding_provider)
        chunk_count = retriever.load_corpus(settings.policies_dir)
        logger.info(
            "RETRIEVAL_MODE=in_memory - loaded %d active chunks from %s",
            chunk_count,
            settings.policies_dir,
        )
        return retriever

    if settings.retrieval_mode == "pgvector":
        logger.info(
            "RETRIEVAL_MODE=pgvector - using persistent hybrid retrieval "
            "(requires the schema to be migrated and the corpus ingested separately)."
        )
        return PgVectorHybridRetriever(session_factory, embedding_provider)

    raise RuntimeError(f"Unknown RETRIEVAL_MODE: {settings.retrieval_mode!r}")
