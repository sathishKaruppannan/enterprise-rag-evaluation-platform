from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class DatasetVersionSummary(BaseModel):
    dataset_version: str
    description: str
    case_count: int


class EvaluationCaseView(BaseModel):
    id: str
    question: str
    reference_answer: str
    expected_document_ids: list[str]
    expected_chunk_ids: list[str]
    required_claims: list[str]
    forbidden_claims: list[str]
    category: str
    difficulty: str
    risk_level: str
    expected_response_status: str
    policy_as_of_date: date
    dataset_version: str
    split: str
    notes: str | None
