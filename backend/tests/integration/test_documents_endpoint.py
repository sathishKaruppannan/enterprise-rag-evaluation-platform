"""Document management endpoint tests. Skip (not fail) when Postgres isn't
reachable - see `pg_session_factory`/`ingested_corpus` in conftest.py.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.repositories import document_repository as repo


def test_post_documents_ingest_is_idempotent(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    # The `ingested_corpus` fixture (via `db_client`) already ingested the
    # full corpus before this test body runs - re-ingesting via the API
    # must report every file as unchanged, not duplicate anything.
    response = db_client.post("/api/v1/documents", headers=api_key_header)
    assert response.status_code == 202
    body = response.json()
    assert len(body["ingested"]) == 17  # 17 corpus files
    assert all(item["status"] == "unchanged" for item in body["ingested"])


def test_get_documents_lists_ingested_corpus(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    response = db_client.get("/api/v1/documents", headers=api_key_header)
    assert response.status_code == 200
    documents = response.json()
    assert len(documents) == 16  # 16 distinct document_ids (17 files, CREDIT-001 has 2 versions)

    credit = next(d for d in documents if d["document_id"] == "CREDIT-001")
    assert {v["policy_version"] for v in credit["versions"]} == {"1.0", "2.0"}
    statuses = {v["policy_version"]: v["status"] for v in credit["versions"]}
    assert statuses["2.0"] == "active"
    assert statuses["1.0"] == "superseded"


def test_get_document_detail_and_404(db_client: TestClient, api_key_header: dict[str, str]) -> None:
    response = db_client.get("/api/v1/documents/DEALER-001", headers=api_key_header)
    assert response.status_code == 200
    body = response.json()
    assert len(body["versions"]) == 1
    assert body["versions"][0]["chunk_count"] > 0

    missing = db_client.get("/api/v1/documents/NOT-A-REAL-DOC", headers=api_key_header)
    assert missing.status_code == 404


def test_reindex_document(db_client: TestClient, api_key_header: dict[str, str]) -> None:
    response = db_client.post("/api/v1/documents/DEALER-001/reindex", headers=api_key_header)
    assert response.status_code == 200
    body = response.json()
    assert body["document_id"] == "DEALER-001"
    assert body["chunks_reindexed"] > 0


def test_deactivate_document(
    db_client: TestClient, api_key_header: dict[str, str], db_session
) -> None:
    try:
        response = db_client.post("/api/v1/documents/STIP-001/deactivate", headers=api_key_header)
        assert response.status_code == 200
        body = response.json()
        assert body["is_deactivated"] is True
        assert body["versions_updated"] == 1

        detail = db_client.get("/api/v1/documents/STIP-001", headers=api_key_header)
        assert detail.json()["versions"][0]["is_deactivated"] is True
    finally:
        # Reactivate so later retrieval tests in this shared database aren't
        # affected by this test's side effect.
        repo.set_deactivated(db_session, "STIP-001", is_deactivated=False)
        db_session.commit()


def test_deactivate_unknown_document_returns_404(
    db_client: TestClient, api_key_header: dict[str, str]
) -> None:
    response = db_client.post("/api/v1/documents/NOT-A-REAL-DOC/deactivate", headers=api_key_header)
    assert response.status_code == 404
