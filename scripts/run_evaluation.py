#!/usr/bin/env python3
"""Run the golden evaluation dataset against the live RAG pipeline and
print a summary. Requires the corpus to already be ingested
(`scripts/ingest_documents.py`) and the schema migrated (`alembic upgrade
head`).

Usage (from backend/):
    uv run python ../scripts/run_evaluation.py [--split dev|regression] [--category NAME] [--limit N]

Deterministic metrics always run. RAGAS metrics only run with
OPENAI_API_KEY set - otherwise they're recorded as "skipped_no_credentials",
never a fabricated score. Use --limit to run a small, cheap sample against
a live LLM instead of the full 100-case dataset.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.database.session import create_db_engine, create_session_factory  # noqa: E402
from app.evaluation.datasets.loader import load_dataset  # noqa: E402
from app.evaluation.ragas.adapter import RagasEvaluator  # noqa: E402
from app.providers.mock_provider import MockEmbeddingProvider, MockLLMProvider  # noqa: E402
from app.rag.retrieval.pgvector_retriever import PgVectorHybridRetriever  # noqa: E402
from app.services.evaluation_service import EvaluationService  # noqa: E402
from app.services.rag_service import RagService  # noqa: E402


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-version", default="1.0")
    parser.add_argument("--split", choices=["dev", "regression"], default=None)
    parser.add_argument("--category", default=None)
    parser.add_argument(
        "--limit", type=int, default=None, help="Run only the first N matching cases"
    )
    args = parser.parse_args()

    settings = get_settings()
    dataset_path = settings.datasets_dir / f"golden_v{args.dataset_version}.json"
    dataset = load_dataset(dataset_path)
    cases = dataset.filter(split=args.split, category=args.category)
    if args.limit is not None:
        cases = cases[: args.limit]
    if not cases:
        print("No cases matched the given filters.")
        return 1

    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)

    if settings.openai_api_key:
        from openai import OpenAI

        from app.providers.openai_provider import OpenAIChatProvider, OpenAIEmbeddingProvider

        client = OpenAI(api_key=settings.openai_api_key)
        embedding_provider = OpenAIEmbeddingProvider(client, settings.embedding_model)
        llm_provider = OpenAIChatProvider(client, settings.llm_generation_model)
        print(f"Using live OpenAI providers (llm={settings.llm_generation_model}).")
    else:
        embedding_provider = MockEmbeddingProvider(dim=settings.embedding_dimension)
        llm_provider = MockLLMProvider()
        print("OPENAI_API_KEY not set - using mock providers (not live LLM output).")

    ragas_evaluator = RagasEvaluator(
        openai_api_key=settings.openai_api_key,
        llm_model=settings.llm_evaluator_model,
        embedding_model=settings.embedding_model,
    )
    if not ragas_evaluator.is_available:
        print("RAGAS metrics will be recorded as skipped_no_credentials (no OPENAI_API_KEY).")

    retriever = PgVectorHybridRetriever(session_factory, embedding_provider)
    rag_service = RagService(
        retriever, llm_provider, top_k=settings.retrieval_top_k, min_score=settings.retrieval_min_score
    )

    with session_factory() as session:
        service = EvaluationService(session, rag_service, ragas_evaluator, settings)
        batch_id, results = await service.evaluate_cases(cases)
        session.commit()

    print(f"\nBatch {batch_id}: {len(results)} cases run.\n")

    status_matches = sum(1 for r in results if r.response_status == r.expected_response_status)
    print(f"Abstention/status accuracy: {status_matches}/{len(results)}")

    totals: dict[str, list[float]] = defaultdict(list)
    for r in results:
        for metric in r.deterministic_scores + r.ragas_scores:
            if metric.status == "computed" and metric.value is not None:
                totals[metric.name].append(metric.value)

    print("\nAverage computed score by metric (excludes not_applicable/skipped):")
    for name, values in sorted(totals.items()):
        print(f"  {name}: {sum(values) / len(values):.3f} (n={len(values)})")

    failing_required_claims = [
        r.case_id
        for r in results
        for metric in r.deterministic_scores
        if metric.name == "required_claim_coverage" and metric.status == "computed" and metric.value < 1.0
    ]
    failing_forbidden_claims = [
        r.case_id
        for r in results
        for metric in r.deterministic_scores
        if metric.name == "forbidden_claim_absence" and metric.status == "computed" and metric.value < 1.0
    ]
    if failing_required_claims:
        print(f"\nCases missing a required claim: {failing_required_claims}")
    if failing_forbidden_claims:
        print(f"Cases containing a forbidden claim (e.g. a wrong number): {failing_forbidden_claims}")

    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
