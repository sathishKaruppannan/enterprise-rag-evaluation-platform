"""Dataset Management read endpoint tests (Phase 7). File-based, no
database needed - uses the plain `client` fixture.
"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_list_datasets(client: TestClient, api_key_header: dict[str, str]) -> None:
    response = client.get("/api/v1/datasets", headers=api_key_header)
    assert response.status_code == 200
    body = response.json()
    golden = next(d for d in body if d["dataset_version"] == "1.0")
    assert golden["case_count"] == 100


def test_list_cases_for_a_version(client: TestClient, api_key_header: dict[str, str]) -> None:
    response = client.get("/api/v1/datasets/1.0/cases", headers=api_key_header)
    assert response.status_code == 200
    cases = response.json()
    assert len(cases) == 100


def test_list_cases_filtered_by_split(client: TestClient, api_key_header: dict[str, str]) -> None:
    dev = client.get(
        "/api/v1/datasets/1.0/cases", params={"split": "dev"}, headers=api_key_header
    ).json()
    regression = client.get(
        "/api/v1/datasets/1.0/cases", params={"split": "regression"}, headers=api_key_header
    ).json()
    assert len(dev) == 66
    assert len(regression) == 34


def test_list_cases_filtered_by_category(
    client: TestClient, api_key_header: dict[str, str]
) -> None:
    response = client.get(
        "/api/v1/datasets/1.0/cases",
        params={"category": "standard_business_question"},
        headers=api_key_header,
    )
    cases = response.json()
    assert len(cases) == 30
    assert all(c["category"] == "standard_business_question" for c in cases)


def test_unknown_dataset_version_returns_404(
    client: TestClient, api_key_header: dict[str, str]
) -> None:
    response = client.get("/api/v1/datasets/99.0/cases", headers=api_key_header)
    assert response.status_code == 404


def test_datasets_require_api_key(client: TestClient) -> None:
    response = client.get("/api/v1/datasets")
    assert response.status_code == 401
