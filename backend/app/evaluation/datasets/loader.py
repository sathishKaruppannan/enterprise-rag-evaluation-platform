"""Loads the golden evaluation dataset from `data/datasets/*.json`.

Deliberately file-based rather than DB-backed (no `EvaluationDataset`/
`DatasetVersion`/`EvaluationCase` tables): the dataset is version-controlled
data, exactly like `data/policies/`, and nothing yet needs to edit cases
live - that's Phase 7's Dataset Management UI. Only what actually happened
when the dataset was run (`EvaluationRun`/`EvaluationScore`) is persisted
to the database (`app/database/models.py`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class EvaluationCase:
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
    notes: str | None = None


@dataclass(frozen=True)
class GoldenDataset:
    dataset_version: str
    description: str
    cases: list[EvaluationCase]

    def filter(
        self, *, split: str | None = None, category: str | None = None
    ) -> list[EvaluationCase]:
        result = self.cases
        if split is not None:
            result = [c for c in result if c.split == split]
        if category is not None:
            result = [c for c in result if c.category == category]
        return result


def list_available_versions(datasets_dir: Path) -> list[str]:
    """Phase 7's Dataset Management page needs to know what versions
    exist before loading one - globs `golden_v*.json` rather than
    hardcoding "1.0", so a future `golden_v2.0.json` shows up with no
    code change.
    """
    versions = []
    for path in sorted(Path(datasets_dir).glob("golden_v*.json")):
        versions.append(path.stem.removeprefix("golden_v"))
    return versions


def load_dataset(path: Path) -> GoldenDataset:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    cases = [
        EvaluationCase(
            id=c["id"],
            question=c["question"],
            reference_answer=c["reference_answer"],
            expected_document_ids=c["expected_document_ids"],
            expected_chunk_ids=c["expected_chunk_ids"],
            required_claims=c["required_claims"],
            forbidden_claims=c["forbidden_claims"],
            category=c["category"],
            difficulty=c["difficulty"],
            risk_level=c["risk_level"],
            expected_response_status=c["expected_response_status"],
            policy_as_of_date=date.fromisoformat(c["policy_as_of_date"]),
            dataset_version=c["dataset_version"],
            split=c["split"],
            notes=c.get("notes"),
        )
        for c in raw["cases"]
    ]
    return GoldenDataset(
        dataset_version=raw["dataset_version"], description=raw["description"], cases=cases
    )
