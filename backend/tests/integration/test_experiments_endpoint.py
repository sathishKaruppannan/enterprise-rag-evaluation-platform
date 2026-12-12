"""Experiment endpoint tests (Phase 6). Run against a small case subset
against the real ingested corpus, not the full 100-case dataset, to stay
fast - mirrors `test_evaluation_endpoint.py`'s pattern.
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import EvaluationRunORM


def _create_experiment(
    db_client: TestClient,
    api_key_header: dict[str, str],
    *,
    name: str,
    config: dict | None = None,
    split: str | None = None,
) -> str:
    response = db_client.post(
        "/api/v1/experiments",
        json={"name": name, "config": config or {}, "dataset_version": "1.0", "split": split},
        headers=api_key_header,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_create_run_and_read_experiment_results(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    experiment_id = _create_experiment(db_client, api_key_header, name="baseline top_k=5")

    run_response = db_client.post(
        f"/api/v1/experiments/{experiment_id}/run",
        json={"case_ids": ["UW-006", "UW-051"]},
        headers=api_key_header,
    )
    assert run_response.status_code == 200, run_response.text
    run_body = run_response.json()
    assert run_body["cases_run"] == 2
    assert run_body["experiment_id"] == experiment_id

    summary = db_client.get(f"/api/v1/experiments/{experiment_id}", headers=api_key_header).json()
    assert summary["status"] == "completed"
    assert summary["batch_id"] == run_body["batch_id"]

    results = db_client.get(f"/api/v1/experiments/{experiment_id}/results", headers=api_key_header)
    assert results.status_code == 200
    results_body = results.json()
    assert {r["case_id"] for r in results_body} == {"UW-006", "UW-051"}


def test_rerunning_a_completed_experiment_is_rejected(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    experiment_id = _create_experiment(db_client, api_key_header, name="run-once")
    first = db_client.post(
        f"/api/v1/experiments/{experiment_id}/run",
        json={"case_ids": ["UW-006"]},
        headers=api_key_header,
    )
    assert first.status_code == 200

    second = db_client.post(
        f"/api/v1/experiments/{experiment_id}/run",
        json={"case_ids": ["UW-006"]},
        headers=api_key_header,
    )
    assert second.status_code == 400


def test_running_with_no_matching_cases_marks_experiment_failed(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    experiment_id = _create_experiment(db_client, api_key_header, name="no-match")
    response = db_client.post(
        f"/api/v1/experiments/{experiment_id}/run",
        json={"case_ids": ["NOT-A-REAL-CASE-ID"]},
        headers=api_key_header,
    )
    assert response.status_code == 400

    summary = db_client.get(f"/api/v1/experiments/{experiment_id}", headers=api_key_header).json()
    assert summary["status"] == "failed"
    assert summary["error"]


def test_top_k_override_actually_changes_retrieval_behavior(
    db_client: TestClient, api_key_header: dict[str, str], db_session: Session
) -> None:
    """Not just an echo of the config field - proves the override is
    wired all the way through to the real retriever: top_k=1 must
    retrieve at most one document, where the default (top_k=5) can
    retrieve more for the same question. Verified directly against the
    persisted `evaluation_runs` row, since the API's results schema
    doesn't expose `retrieved_document_ids`.
    """
    narrow_id = _create_experiment(
        db_client, api_key_header, name="top_k=1", config={"retrieval_top_k": 1}
    )
    db_client.post(
        f"/api/v1/experiments/{narrow_id}/run",
        json={"case_ids": ["UW-006"]},
        headers=api_key_header,
    )
    wide_id = _create_experiment(
        db_client, api_key_header, name="top_k=5 default", config={"retrieval_top_k": 5}
    )
    db_client.post(
        f"/api/v1/experiments/{wide_id}/run",
        json={"case_ids": ["UW-006"]},
        headers=api_key_header,
    )

    narrow_run = (
        db_session.query(EvaluationRunORM)
        .filter_by(experiment_id=uuid.UUID(narrow_id), case_id="UW-006")
        .one()
    )
    wide_run = (
        db_session.query(EvaluationRunORM)
        .filter_by(experiment_id=uuid.UUID(wide_id), case_id="UW-006")
        .one()
    )
    assert len(narrow_run.retrieved_document_ids) <= 1
    assert len(wide_run.retrieved_document_ids) >= len(narrow_run.retrieved_document_ids)


def test_compare_rejects_experiments_with_different_datasets(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    baseline_id = _create_experiment(db_client, api_key_header, name="baseline")
    db_client.post(
        f"/api/v1/experiments/{baseline_id}/run",
        json={"case_ids": ["UW-006"]},
        headers=api_key_header,
    )

    candidate_id = _create_experiment(
        db_client, api_key_header, name="candidate-different-split", split="dev"
    )
    db_client.post(
        f"/api/v1/experiments/{candidate_id}/run",
        json={"case_ids": ["UW-006"]},
        headers=api_key_header,
    )

    response = db_client.post(
        "/api/v1/experiments/compare",
        json={"baseline_experiment_id": baseline_id, "candidate_experiment_id": candidate_id},
        headers=api_key_header,
    )
    # baseline has split=None (all), candidate has split="dev" - rejected, not silently compared.
    assert response.status_code == 400
    assert "split" in response.json()["detail"].lower()


def test_compare_two_completed_experiments_returns_a_gate_report(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    baseline_id = _create_experiment(db_client, api_key_header, name="baseline")
    db_client.post(
        f"/api/v1/experiments/{baseline_id}/run",
        json={"case_ids": ["UW-006", "UW-051"]},
        headers=api_key_header,
    )
    candidate_id = _create_experiment(
        db_client, api_key_header, name="candidate", config={"retrieval_top_k": 10}
    )
    db_client.post(
        f"/api/v1/experiments/{candidate_id}/run",
        json={"case_ids": ["UW-006", "UW-051"]},
        headers=api_key_header,
    )

    response = db_client.post(
        "/api/v1/experiments/compare",
        json={"baseline_experiment_id": baseline_id, "candidate_experiment_id": candidate_id},
        headers=api_key_header,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["baseline_experiment_id"] == baseline_id
    assert body["candidate_experiment_id"] == candidate_id
    assert isinstance(body["blocked"], bool)
    assert isinstance(body["gate_rules"], list)


def test_experiments_require_api_key(db_client: TestClient) -> None:
    response = db_client.post("/api/v1/experiments", json={"name": "no-auth"})
    assert response.status_code == 401
