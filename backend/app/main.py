from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import Session, sessionmaker

from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.database.session import create_db_engine, create_session_factory
from app.evaluation.ragas.adapter import RagasEvaluator
from app.observability.base import ObservabilityProvider
from app.observability.noop import NoopObservabilityProvider
from app.providers.base import EmbeddingProvider, LLMProvider
from app.providers.mock_provider import MockEmbeddingProvider, MockLLMProvider
from app.rag.retrieval.base import Retriever
from app.rag.retrieval.in_memory import InMemoryRetriever
from app.rag.retrieval.pgvector_retriever import PgVectorHybridRetriever
from app.services.rag_service import RagService

logger = logging.getLogger(__name__)


def _build_providers(settings: Settings) -> tuple[EmbeddingProvider, LLMProvider]:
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


def _build_retriever(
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


def _build_observability_provider(settings: Settings) -> ObservabilityProvider:
    mode = settings.observability_provider

    if mode == "noop":
        return NoopObservabilityProvider()

    if mode == "langsmith":
        if not settings.langsmith_api_key:
            raise RuntimeError("OBSERVABILITY_PROVIDER=langsmith but LANGSMITH_API_KEY is not set")
        from app.observability.langsmith import LangSmithObservabilityProvider

        return LangSmithObservabilityProvider(
            api_key=settings.langsmith_api_key,
            project=settings.langsmith_project,
            endpoint=settings.langsmith_endpoint,
        )

    if mode == "langfuse":
        if not (settings.langfuse_public_key and settings.langfuse_secret_key):
            raise RuntimeError(
                "OBSERVABILITY_PROVIDER=langfuse but LANGFUSE_PUBLIC_KEY/LANGFUSE_SECRET_KEY "
                "are not set"
            )
        from app.observability.langfuse import LangfuseObservabilityProvider

        return LangfuseObservabilityProvider(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            base_url=settings.langfuse_base_url,
        )

    if mode == "dual":
        from app.observability.dual import DualObservabilityProvider

        providers: list[ObservabilityProvider] = []
        sub_settings = settings.model_copy(update={"observability_provider": "langsmith"})
        if settings.langsmith_api_key:
            providers.append(_build_observability_provider(sub_settings))
        sub_settings = settings.model_copy(update={"observability_provider": "langfuse"})
        if settings.langfuse_public_key and settings.langfuse_secret_key:
            providers.append(_build_observability_provider(sub_settings))
        if not providers:
            raise RuntimeError(
                "OBSERVABILITY_PROVIDER=dual but neither LangSmith nor Langfuse credentials "
                "are configured"
            )
        return DualObservabilityProvider(providers)

    raise RuntimeError(f"Unknown OBSERVABILITY_PROVIDER: {mode!r}")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)

    embedding_provider, llm_provider = _build_providers(settings)

    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)

    app.state.settings = settings
    app.state.embedding_provider = embedding_provider
    app.state.db_session_factory = session_factory
    app.state.observability_provider = _build_observability_provider(settings)
    logger.info("OBSERVABILITY_PROVIDER=%s", settings.observability_provider)
    app.state.ragas_evaluator = RagasEvaluator(
        openai_api_key=settings.openai_api_key,
        llm_model=settings.llm_evaluator_model,
        embedding_model=settings.embedding_model,
    )
    app.state.rag_service = RagService(
        _build_retriever(settings, embedding_provider, session_factory),
        llm_provider,
        top_k=settings.retrieval_top_k,
        min_score=settings.retrieval_min_score,
    )
    yield
    app.state.observability_provider.flush()
    engine.dispose()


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
