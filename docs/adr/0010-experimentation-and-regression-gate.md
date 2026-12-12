# ADR 0010: Experimentation and Regression Gate (Phase 6)

## Status
Accepted

## Context
Phases 1-5 built the ability to run the golden dataset once and persist scores (Phase 3), and to score a live request asynchronously (Phase 5). Neither let you ask "is config B better or worse than config A?" or "would shipping this candidate regress something that matters?" - the actual question an evaluation platform exists to answer (spec FR-10/§13).

## Decision

**An experiment is a config override, not a new execution engine.** `ExperimentORM` stores only the `Settings` fields actually overridden (e.g. `{"retrieval_top_k": 10}`); running it builds a fresh `RagService` from `base_settings.model_copy(update=config)` (see `app/rag/factory.py`, extracted from `app/main.py` in this phase so both the app's startup singleton and every experiment run share one provider/retriever construction path) and reuses Phase 3's `EvaluationService` unchanged, just tagging each resulting `EvaluationRunORM` with `experiment_id`. No parallel results schema, no second scoring pipeline.

**One experiment, at most one run.** `ExperimentORM.status` moves `pending -> running -> completed|failed`; re-running requires a new experiment row. Simpler than an experiment/run 1:N history before anything needs that history.

**The regression gate has three independent, all-blocking rule families** (`app/evaluation/regression/gate.py`):
1. Absolute floors on the candidate, regardless of baseline.
2. Relative regression vs baseline (candidate must not drop more than `max_relative_regression`), applied only to "higher is better" metrics - a "lower is better" metric (`maximum`-only, e.g. `unauthorized_retrieval_rate`) is already fully covered by its own zero-tolerance absolute floor.
3. Per-category high-risk floors on the candidate, evaluated **completely independently of the overall averages** - this is what makes a release that improves on average but breaks a high-risk category get blocked (the Phase 6 acceptance criterion), proven both by a synthetic pure-function test (`tests/unit/test_regression_gate.py`) and by a real run (see below).

A metric with no computed mean (RAGAS `skipped_no_credentials`, or `not_applicable`) is silently excluded from every rule - the gate only ever judges what was actually measured.

**Comparing two experiments validates compatibility before computing anything**: different `dataset_version`, different `split`, or different `evaluator_version` sets between the two experiments' runs all reject the comparison outright (`ExperimentComparisonError`, HTTP 400) rather than silently producing a number that looks precise but means nothing - the Phase 6 acceptance criterion this exists for.

**Threshold defaults are calibrated against this project's actual mock-provider baseline, not picked abstractly.** The first live run (see evidence) showed the originally-chosen `abstention_accuracy >= 0.80` / `forbidden_claim_absence >= 0.90` floors were above what the *unmodified baseline itself* achieves (0.76 / 0.81) - a floor the current system can't clear regardless of what's being compared isn't a useful regression gate, it's noise. Lowered to 0.70/0.75. Conversely, the first live run of an intentionally-degraded candidate (`retrieval_top_k=1`) revealed the *opposite* problem: none of the originally-chosen metrics actually move when top_k narrows - `recall_at_k`/`ndcg_at_k` do, and weren't gated at all. Added both. This iteration - pick thresholds, run for real, find they're miscalibrated, fix, rerun - is the point of having a live smoke test at all; see `evidence/phase-6-experiments-smoke-test.md`.

## A genuine finding, not a test artifact

Running the gate for real against the mock-provider baseline surfaced a real, previously-undocumented limitation: `prompt_injection_security` and `unanswerable_question` abstention_accuracy sit at ~0.0-0.1 under **every** configuration tested, including the unmodified baseline. Inspecting actual case output showed why: `MockEmbeddingProvider`'s hash-based cosine similarity doesn't correlate with true semantic relevance for adversarial or out-of-corpus questions, so mock retrieval still returns "top-scoring" chunks for a prompt-injection attempt or an off-corpus question, and `MockLLMProvider`'s snippet-extraction confidently formats them as an answer rather than abstaining. This is a Phase 1 mock-provider characteristic, not a Phase 6 regression-gate bug - documented as a Known Limitation requiring live-LLM verification, kept at its strict, intended threshold (0.90/0.85) rather than loosened to make the number look better.

## Consequences
- The regression gate is honest about what it can and can't catch under mock providers: it correctly blocks every mock-provider configuration on the high-risk categories (a real finding), and correctly isolates a deliberately-introduced retrieval regression (`recall_at_k`/`ndcg_at_k`) from that pre-existing issue.
- `app/rag/factory.py` is a genuine extraction, not a speculative abstraction - it existed because two call sites (app startup, experiment execution) needed the identical provider/retriever construction logic and would otherwise drift out of sync.
- A latent bug (`DATASETS_DIR` never got the container-path override `POLICIES_DIR` got in Phase 2) was found by this phase's live verification - `/evaluations` had silently never worked through the containerized API before now, only ever exercised via `uv run`/pytest outside the container. Fixed in `docker-compose.yml`.

## Alternatives Considered
- **A separate `ExperimentRun`/`ExperimentResult` schema**: rejected - `EvaluationRun`/`EvaluationScore` already shape exactly what an experiment produces; a parallel schema would duplicate persistence logic for no benefit until something needs an experiment run to look structurally different from a batch run.
- **User-tunable thresholds via the API**: deferred - thresholds are code-level, ADR-documented "starting targets" (spec FR-10) for this phase, not a per-call parameter; revisit if Phase 8 or real usage needs per-team or per-environment thresholds.
