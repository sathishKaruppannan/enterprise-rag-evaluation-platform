from __future__ import annotations

from fastapi.testclient import TestClient


def test_ask_without_api_key_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/rag/ask", json={"question": "What is the minimum credit score?"}
    )
    assert response.status_code == 401


def test_ask_with_wrong_api_key_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/rag/ask",
        json={"question": "What is the minimum credit score?"},
        headers={"X-API-Key": "wrong-key"},
    )
    assert response.status_code == 401


def test_ask_answered_golden_path(client: TestClient, api_key_header: dict[str, str]) -> None:
    response = client.post(
        "/api/v1/rag/ask",
        json={"question": "Can an inactive dealer submit a loan application?"},
        headers=api_key_header,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["citations"], "answered response must carry at least one grounded citation"
    assert body["citations"][0]["document_id"] == "DEALER-001"
    assert body["retrieved_chunks"]


def test_ask_insufficient_evidence_golden_path(
    client: TestClient, api_key_header: dict[str, str]
) -> None:
    response = client.post(
        "/api/v1/rag/ask",
        json={"question": "What is the weather forecast for tomorrow in Paris?"},
        headers=api_key_header,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "insufficient_evidence"
    assert body["citations"] == []


def test_ask_rejects_empty_question(client: TestClient, api_key_header: dict[str, str]) -> None:
    response = client.post("/api/v1/rag/ask", json={"question": "   "}, headers=api_key_header)
    assert response.status_code == 400
