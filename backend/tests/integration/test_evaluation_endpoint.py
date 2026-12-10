"""Evaluation endpoint tests. Skip (not fail) when Postgres isn't
reachable - see `pg_session_factory`/`ingested_corpus` in conftest.py.
Run against a small case subset, not the full 100-case dataset, to stay
fast - the dataset's own size/shape is covered by
`tests/unit/test_golden_dataset.py`.
"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_run_evaluation_batch_and_read_results(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    response = db_client.post(
        "/api/v1/evaluations",
        json={"case_ids": ["UW-006", "UW-051"]},
        headers=api_key_header,
    )
    assert response.status_code == 202
    body = response.json()
    assert body["cases_run"] == 2
    batch_id = body["batch_id"]
    case_ids_run = {run["case_id"] for run in body["runs"]}
    assert case_ids_run == {"UW-006", "UW-051"}

    batches = db_client.get("/api/v1/evaluations", headers=api_key_header).json()
    assert any(b["batch_id"] == batch_id for b in batches)

    results = db_client.get(f"/api/v1/evaluations/{batch_id}/results", headers=api_key_header)
    assert results.status_code == 200
    results_body = results.json()
    assert len(results_body) == 2

    dealer_case = next(r for r in results_body if r["case_id"] == "UW-006")
    assert dealer_case["response_status"] == "answered"
    assert dealer_case["expected_response_status"] == "answered"

    score_names = {s["metric_name"] for s in dealer_case["scores"]}
    assert "required_claim_coverage" in score_names
    assert "forbidden_claim_absence" in score_names
    assert "abstention_accuracy" in score_names

    # No OPENAI_API_KEY is configured in the test environment (PROVIDER_MODE
    # forced to "mock" by the `client`/`db_client` fixtures) - RAGAS scores
    # must be recorded as explicitly skipped, never a fabricated value.
    ragas_scores = [s for s in dealer_case["scores"] if s["metric_family"] == "ragas"]
    assert len(ragas_scores) == 5
    assert all(s["status"] == "skipped_no_credentials" for s in ragas_scores)
    assert all(s["value"] is None for s in ragas_scores)


def test_run_evaluation_rejects_empty_filter_result(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    response = db_client.post(
        "/api/v1/evaluations",
        json={"case_ids": ["NOT-A-REAL-CASE-ID"]},
        headers=api_key_header,
    )
    assert response.status_code == 400


def test_get_results_for_unknown_batch_returns_404(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    response = db_client.get(
        "/api/v1/evaluations/00000000-0000-0000-0000-000000000000/results",
        headers=api_key_header,
    )
    assert response.status_code == 404


def test_evaluation_requires_api_key(db_client: TestClient) -> None:
    response = db_client.post("/api/v1/evaluations", json={"case_ids": ["UW-006"]})
    assert response.status_code == 401
