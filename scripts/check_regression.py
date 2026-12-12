#!/usr/bin/env python3
"""Compare two completed experiments through the Phase 6 regression gate
and print a report. Exits nonzero if the candidate is blocked, so this is
meant to be wired into a CI step (spec FR-10/§13's "regression simulation"
requirement) - a blocked gate must actually fail the pipeline, not just
print a warning.

Usage (from backend/):
    uv run python ../scripts/check_regression.py --baseline-id <uuid> --candidate-id <uuid>

Exit codes:
    0 - candidate passes the gate (not blocked)
    1 - candidate is blocked by the gate
    2 - the two experiments couldn't be compared at all (different
        dataset/split/evaluator version, missing/incomplete experiment)
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.database.session import create_db_engine, create_session_factory  # noqa: E402
from app.services.experiment_service import (  # noqa: E402
    ExperimentComparisonError,
    compare_experiments,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-id", required=True, type=uuid.UUID)
    parser.add_argument("--candidate-id", required=True, type=uuid.UUID)
    args = parser.parse_args()

    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)

    with session_factory() as session:
        try:
            result = compare_experiments(
                session, baseline_id=args.baseline_id, candidate_id=args.candidate_id
            )
        except ExperimentComparisonError as exc:
            print(f"Cannot compare experiments: {exc}")
            return 2

    print(f"Baseline:  {result.baseline.name} ({result.baseline.id})")
    print(f"Candidate: {result.candidate.name} ({result.candidate.id})")
    print(f"Dataset {result.baseline.dataset_version!r}, split {result.baseline.split!r}\n")

    print("Overall metrics (candidate vs baseline):")
    for name in sorted(set(result.baseline_overall) | set(result.candidate_overall)):
        b = result.baseline_overall.get(name)
        c = result.candidate_overall.get(name)
        b_str = f"{b.mean:.3f}" if b and b.mean is not None else "n/a"
        c_str = f"{c.mean:.3f}" if c and c.mean is not None else "n/a"
        print(f"  {name}: baseline={b_str}  candidate={c_str}")

    print("\nGate rules:")
    for rule in result.gate_report.rules:
        status = "PASS" if rule.passed else "FAIL"
        category_part = f" [{rule.category}]" if rule.category else ""
        print(
            f"  [{status}] {rule.rule}{category_part} {rule.metric_name} "
            f"(candidate={rule.candidate_value}, baseline={rule.baseline_value}) "
            f"- requires {rule.threshold_description}"
        )

    if result.gate_report.blocked:
        print("\nBLOCKED: candidate fails one or more regression gate rules.")
        return 1

    print("\nPASS: candidate clears the regression gate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
