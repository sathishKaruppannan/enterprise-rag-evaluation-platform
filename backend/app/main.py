from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.providers.base import EmbeddingProvider, LLMProvider
from app.providers.mock_provider import MockEmbeddingProvider, MockLLMProvider
from app.rag.retrieval.in_memory import InMemoryRetriever
from app.services.rag_service import RagService

logger = logging.getLogger(__name__)


def _build_providers(settings: Settings) -> tuple[EmbeddingProvider, LLMProvider]:
    mode = settings.provider_mode
    if mode == "mock":
        logger.info("PROVIDER_MODE=mock - using deterministic, network-free providers.")
        return MockEmbeddingProvider(), MockLLMProvider()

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
    return MockEmbeddingProvider(), MockLLMProvider()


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


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)

    embedding_provider, llm_provider = _build_providers(settings)

    retriever = InMemoryRetriever(embedding_provider)
    chunk_count = retriever.load_corpus(settings.policies_dir)
    logger.info("Loaded %d active chunks from %s", chunk_count, settings.policies_dir)

    app.state.settings = settings
    app.state.rag_service = RagService(
        retriever,
        llm_provider,
        top_k=settings.retrieval_top_k,
        min_score=settings.retrieval_min_score,
    )
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Enterprise RAG Evaluation & Observability Platform",
        version="0.1.0",
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
