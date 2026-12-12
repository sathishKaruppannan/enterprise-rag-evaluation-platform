from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.database.session import create_db_engine, create_session_factory
from app.evaluation.ragas.adapter import RagasEvaluator
from app.observability.base import ObservabilityProvider
from app.observability.noop import NoopObservabilityProvider
from app.rag.factory import build_providers, build_retriever
from app.services.rag_service import RagService

logger = logging.getLogger(__name__)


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

    embedding_provider, llm_provider = build_providers(settings)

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
        build_retriever(settings, embedding_provider, session_factory),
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
    settings = get_settings()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health_router)
    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
