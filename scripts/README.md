# Scripts

Operational CLI scripts, run via `uv run scripts/<name>.py` once the backend package exists.

| Script | Purpose | Introduced in |
|---|---|---|
| `seed_data.py` | Load synthetic policy documents and demo requests for local dev | Phase 2 |
| `ingest_documents.py` | Ingest documents from `data/policies/` into the vector store | Phase 2 |
| `run_evaluation.py` | Run RAGAS + deterministic evaluation against a golden dataset version | Phase 3 |
| `run_experiment.py` | Execute an experiment configuration end-to-end | Phase 6 |
| `check_regression.py` | Compare a candidate experiment against baseline; nonzero exit on gate failure (used by CI) | Phase 6 |
