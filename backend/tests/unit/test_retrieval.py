from __future__ import annotations

from pathlib import Path

from app.providers.mock_provider import MockEmbeddingProvider
from app.rag.retrieval.in_memory import InMemoryRetriever

_POLICIES_DIR = Path(__file__).resolve().parents[3] / "data" / "policies"


def test_load_real_corpus_produces_chunks() -> None:
    retriever = InMemoryRetriever(MockEmbeddingProvider())
    count = retriever.load_corpus(_POLICIES_DIR)
    assert count > 0
    assert retriever.is_loaded


def test_superseded_document_is_excluded_from_the_index() -> None:
    retriever = InMemoryRetriever(MockEmbeddingProvider())
    retriever.load_corpus(_POLICIES_DIR)
    results = retriever.retrieve(
        "What was the minimum credit score under the old 2024 policy?", top_k=10, min_score=0.0
    )
    credit_results = [r for r in results if r.chunk.document_id == "CREDIT-001"]
    assert all(r.chunk.metadata.policy_version != "1.0" for r in credit_results)


def test_retrieve_returns_relevant_chunk_for_known_question() -> None:
    retriever = InMemoryRetriever(MockEmbeddingProvider())
    retriever.load_corpus(_POLICIES_DIR)
    results = retriever.retrieve("Can an inactive dealer submit a loan application?", top_k=3)
    assert results
    assert results[0].chunk.document_id == "DEALER-001"
    assert results[0].rank == 1


def test_retrieve_unrelated_question_returns_nothing() -> None:
    retriever = InMemoryRetriever(MockEmbeddingProvider())
    retriever.load_corpus(_POLICIES_DIR)
    results = retriever.retrieve(
        "What is the weather forecast for tomorrow in Paris?", top_k=3, min_score=0.3
    )
    assert results == []
