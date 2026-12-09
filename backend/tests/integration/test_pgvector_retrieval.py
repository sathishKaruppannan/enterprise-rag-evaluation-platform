"""Phase 2 persistent hybrid retrieval tests. Skip (not fail) when Postgres
isn't reachable - see `pg_session_factory`/`ingested_corpus` in conftest.py.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.domain.models import AccessClassification
from app.providers.mock_provider import MockEmbeddingProvider
from app.rag.retrieval.pgvector_retriever import PgVectorHybridRetriever


def test_rag_ask_over_pgvector_returns_ranked_grounded_answer(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    response = db_client.post(
        "/api/v1/rag/ask",
        json={"question": "Can an inactive dealer submit a loan application?"},
        headers=api_key_header,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["citations"][0]["document_id"] == "DEALER-001"

    assert body["retrieved_chunks"], "hybrid retrieval must return ranked results"
    top = body["retrieved_chunks"][0]
    assert top["rank"] == 1
    assert {"document_id", "chunk_id", "rank", "score", "source"} <= top.keys()
    assert top["document_id"] == "DEALER-001"
    # ranks are strictly increasing and scores non-increasing
    ranks = [c["rank"] for c in body["retrieved_chunks"]]
    scores = [c["score"] for c in body["retrieved_chunks"]]
    assert ranks == sorted(ranks)
    assert scores == sorted(scores, reverse=True)


def test_restricted_partner_document_excluded_below_clearance(
    ingested_corpus, pg_session_factory
) -> None:
    settings = get_settings()
    retriever = PgVectorHybridRetriever(
        pg_session_factory, MockEmbeddingProvider(dim=settings.embedding_dimension)
    )
    question = "What is the minimum credit score required by Alpha Auto Capital?"

    public_results = retriever.retrieve(
        question, top_k=10, min_score=0.0, max_access_classification=AccessClassification.PUBLIC
    )
    assert all(r.chunk.document_id != "PARTNER-ALPHA-001" for r in public_results), (
        "a PUBLIC-cleared caller must never receive a RESTRICTED (lending-partner) document"
    )

    restricted_results = retriever.retrieve(
        question,
        top_k=10,
        min_score=0.0,
        max_access_classification=AccessClassification.RESTRICTED,
    )
    assert any(r.chunk.document_id == "PARTNER-ALPHA-001" for r in restricted_results), (
        "sanity check: the restricted document must actually be findable at RESTRICTED "
        "clearance, otherwise the PUBLIC-clearance assertion above would be vacuous"
    )
