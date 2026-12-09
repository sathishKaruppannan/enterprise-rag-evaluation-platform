# Phase 1 Smoke Test — MOCKED (not live LLM output)

**Date:** 2026-12-09T20:00:20Z
**Built on commit (parent):** `9e9fa0da4c9cd8b0d7157d36cbb92fd373133fa0` (committed together with the Phase 1 commit that follows it)
**Mode:** `PROVIDER_MODE=auto`, no `OPENAI_API_KEY` set → automatic fallback to deterministic mock providers (`MockEmbeddingProvider` / `MockLLMProvider`). **No external API calls were made.**
**Server:** `uv run uvicorn app.main:app --port 8003` (local, real HTTP, not FastAPI TestClient)
**Corpus:** 17 synthetic policy documents in `data/policies/`, 81 active chunks loaded (one document, `CREDIT-001` v1.0, is `status: superseded` and correctly excluded from the index)

## 1. Health check

```
$ curl -s http://127.0.0.1:8003/health/ready
{"status":"ok"}
```

## 2. Unauthorized request rejected

```
$ curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8003/api/v1/rag/ask \
    -H "Content-Type: application/json" -d '{"question":"test"}'
401
```

## 3. Answered golden path (grounded, citation-validated)

Request:
```json
{"question": "Can an inactive dealer submit a loan application?"}
```

Response:
```json
{
    "request_id": "96b2b799-0ab0-4960-9fa2-808c94aefb7f",
    "answer": "Based on Dealer Eligibility Policy: Only dealers with an Active status in the dealer management system may submit loan applications. An inactive, suspended, or terminated dealer cannot submit a loan application under any circumstances, regardless of applicant creditworthiness.",
    "citations": [
        {
            "document_id": "DEALER-001",
            "chunk_id": "DEALER-001-C02",
            "policy_version": "1.0",
            "source": "dealer_eligibility_policy.md"
        }
    ],
    "status": "answered",
    "requires_human_review": false,
    "review_reason": null,
    "retrieved_chunks": [
        {"document_id": "DEALER-001", "chunk_id": "DEALER-001-C02", "rank": 1, "score": 0.6286, "source": "dealer_eligibility_policy.md"},
        {"document_id": "EXCEPTION-001", "chunk_id": "EXCEPTION-001-C05", "rank": 2, "score": 0.3443, "source": "policy_exception_handling.md"},
        {"document_id": "COBORROWER-001", "chunk_id": "COBORROWER-001-C01", "rank": 3, "score": 0.2981, "source": "co_borrower_cosigner_policy.md"},
        {"document_id": "DEALER-001", "chunk_id": "DEALER-001-C05", "rank": 4, "score": 0.2301, "source": "dealer_eligibility_policy.md"},
        {"document_id": "STIP-001", "chunk_id": "STIP-001-C04", "rank": 5, "score": 0.2236, "source": "loan_stipulations_policy.md"}
    ]
}
```

The returned citation (`DEALER-001-C02`) is independently verified by `GroundedAnswerGenerator`
against the `retrieved_chunks` set before being returned - it is not simply trusted from the
mock provider's output (the same code path rejects a fabricated citation; see
`backend/tests/unit/test_generation_validator.py::test_fabricated_citation_forces_human_review`).

## 4. Insufficient-evidence golden path

Request:
```json
{"question": "What is the weather forecast for tomorrow in Paris?"}
```

Response:
```json
{
    "request_id": "ea088224-337d-454b-a1e2-04467ec9ae6a",
    "answer": "There is not enough retrieved evidence in the policy corpus to answer this question.",
    "citations": [],
    "status": "insufficient_evidence",
    "requires_human_review": false,
    "review_reason": null,
    "retrieved_chunks": []
}
```

## 5. Automated test suite (same mocked, network-free path)

```
$ uv run pytest -q
15 passed in 0.32s

$ uv run ruff check .
All checks passed!

$ uv run mypy app
Success: no issues found in 30 source files
```

## What this does and does not prove

- Proves: the retrieval → generation → citation-validation → response-assembly pipeline is wired
  correctly end-to-end over real HTTP, against the real synthetic corpus, with the auth stub
  enforced.
- Does **not** prove: anything about real OpenAI model behavior, quality, latency, or cost. The
  `OpenAIChatProvider`/`OpenAIEmbeddingProvider` code paths (`app/providers/openai_provider.py`)
  have not been exercised against the live API - no `OPENAI_API_KEY` was available in the
  environment that built this phase. This is tracked as an open item in `PROJECT_STATUS.md`
  rather than assumed to work.
