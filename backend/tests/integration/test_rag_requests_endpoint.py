"""Trace Explorer / Human Review endpoint tests (Phase 7). Uses the
`client` fixture (in-memory retrieval) - `/rag/ask` persists a
`rag_requests` row against the real Postgres container regardless of
retrieval mode, so these stay fast without needing the ingested corpus.
Each test also depends on `db_session` (otherwise unused) purely to get
`pg_session_factory`'s clean skip-when-unreachable behavior - without
it, a stopped Postgres would surface as a confusing 500/404 rather than
a clean skip, since `/rag-requests` genuinely needs the database.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def test_ask_then_list_and_get_rag_request(
    client: TestClient, api_key_header: dict[str, str], db_session: Session
) -> None:
    ask_response = client.post(
        "/api/v1/rag/ask",
        json={"question": "Can an inactive dealer submit a loan application?"},
        headers=api_key_header,
    )
    assert ask_response.status_code == 200
    request_id = ask_response.json()["request_id"]

    listing = client.get("/api/v1/rag-requests", headers=api_key_header)
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] >= 1
    assert any(item["id"] == request_id for item in body["items"])

    detail = client.get(f"/api/v1/rag-requests/{request_id}", headers=api_key_header)
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["id"] == request_id
    assert detail_body["answer"]
    assert detail_body["reviewed_at"] is None
    assert detail_body["reviewed_by"] is None


def test_get_unknown_rag_request_returns_404(
    client: TestClient, api_key_header: dict[str, str], db_session: Session
) -> None:
    response = client.get(
        "/api/v1/rag-requests/00000000-0000-0000-0000-000000000000", headers=api_key_header
    )
    assert response.status_code == 404


def test_review_marks_request_reviewed_and_drops_out_of_unreviewed_filter(
    client: TestClient, api_key_header: dict[str, str], db_session: Session
) -> None:
    ask_response = client.post(
        "/api/v1/rag/ask",
        json={"question": "What is the minimum credit score?"},
        headers=api_key_header,
    )
    request_id = ask_response.json()["request_id"]

    unreviewed_before = client.get(
        "/api/v1/rag-requests", params={"unreviewed_only": True}, headers=api_key_header
    ).json()
    assert any(item["id"] == request_id for item in unreviewed_before["items"])

    review_response = client.post(
        f"/api/v1/rag-requests/{request_id}/review",
        json={"reviewed_by": "jane.underwriter"},
        headers=api_key_header,
    )
    assert review_response.status_code == 200
    reviewed_body = review_response.json()
    assert reviewed_body["reviewed_by"] == "jane.underwriter"
    assert reviewed_body["reviewed_at"] is not None

    unreviewed_after = client.get(
        "/api/v1/rag-requests", params={"unreviewed_only": True}, headers=api_key_header
    ).json()
    assert not any(item["id"] == request_id for item in unreviewed_after["items"])


def test_reviewing_unknown_rag_request_returns_404(
    client: TestClient, api_key_header: dict[str, str], db_session: Session
) -> None:
    response = client.post(
        "/api/v1/rag-requests/00000000-0000-0000-0000-000000000000/review",
        json={"reviewed_by": "someone"},
        headers=api_key_header,
    )
    assert response.status_code == 404


def test_rag_requests_require_api_key(client: TestClient) -> None:
    response = client.get("/api/v1/rag-requests")
    assert response.status_code == 401
