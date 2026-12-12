# Scripts

Operational CLI scripts, run via `uv run scripts/<name>.py` once the backend package exists.

| Script | Purpose | Introduced in |
|---|---|---|
| `seed_data.py` | Load synthetic policy documents and demo requests for local dev | Phase 2 |
| `ingest_documents.py` | Ingest documents from `data/policies/` into the vector store | Phase 2 |
| `run_evaluation.py` | Run RAGAS + deterministic evaluation against a golden dataset version | Phase 3 |
| `check_regression.py` | Compare a candidate experiment against baseline through the regression gate; nonzero exit on gate failure (used by CI) | Phase 6 |

Phase 0's scaffold anticipated a separate `run_experiment.py` CLI script; it wasn't built -
creating and running an experiment is done through the API (`POST /experiments`,
`POST /experiments/{id}/run`), which is also how the Phase 6 smoke test exercised it
(`evidence/phase-6-experiments-smoke-test.md`). Only the comparison step - the part meant to run
unattended in CI - has a dedicated CLI.
