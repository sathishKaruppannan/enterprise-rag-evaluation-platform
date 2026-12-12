# CLAUDE.md — Persistent Project Instructions

This file encodes the standing working rules for this repository. Read it before starting any new phase or session. It summarizes and operationalizes the full master spec; see `IMPLEMENTATION_PLAN.md` for the phase roadmap and `PROJECT_STATUS.md` for current state.

## What this project is

Enterprise RAG Evaluation & Observability Platform. A fictional automotive-lending underwriting assistant is the business use case, but the actual subject of the project is **AI engineering operational quality**: retrieval/generation correctness, RAGAS + deterministic evaluation, LangSmith/Langfuse observability, experiment management, and regression gating. All policy documents, customer data, and lending rules are synthetic — never use real confidential data.

The assistant answers policy questions only. It never makes or implies final lending decisions.

## Working rules (non-negotiable)

1. **Inspect before modifying.** Read current repo state before changing files; don't assume.
2. **Verify SDK docs before using an external API.** Package versions for RAGAS/LangChain/LangSmith/Langfuse move fast and have known breakage (see ADR 0003) — check current docs/changelogs before writing integration code, don't rely on memorized examples.
3. **No placeholder implementations in a phase marked complete.** A phase isn't done until its acceptance criteria (see `IMPLEMENTATION_PLAN.md`) are actually met and tested.
4. **Never silently fabricate evaluation results, test results, performance numbers, or execution evidence.** If something can't be verified (e.g., no API credentials), say so explicitly and mark it "not live-verified" — don't invent a plausible-looking number.
5. **Distinguish mocked vs. live integrations everywhere** — in code comments where non-obvious, in `evidence/`, and in status reporting. Default CI must not depend on paid external AI services; live evaluation is a separate, explicitly-triggered workflow.
6. **Do not commit, push, or deploy remotely without explicit user authorization for that specific action.** A prior approval doesn't carry forward to a new push/deploy.
7. **Do not provision paid cloud infrastructure without explicit approval.**
8. **Do not make unnecessary paid API calls.** Use mocked providers for deterministic tests; batch/sample live evaluation runs; respect `EXPERIMENT_BUDGET_USD` and `EVALUATION_SAMPLING_RATE`.
9. **Use dependency injection for all external services** (LLM provider, embedding provider, observability provider) — business logic depends on protocols/interfaces in `app/providers/` and `app/observability/base.py`, never on a concrete SDK directly.
10. **Keep credentials in environment variables only**, documented in `.env.example` with empty/placeholder values. Never commit a real `.env`.
11. **Update `PROJECT_STATUS.md` after every phase** (or meaningful chunk of work within a phase).
12. **Document architectural decisions as ADRs** in `docs/adr/` when a decision affects architecture, security, cost, or scope — not for routine implementation choices.
13. **Prefer simple, maintainable solutions.** No new framework/dependency without explaining why the existing stack doesn't cover it. No speculative abstractions for hypothetical future requirements.
14. **Run relevant tests after each implementation milestone** and fix discovered issues before moving on — don't accumulate known-broken state.
15. **For ambiguous-but-low-risk decisions, pick a sensible default and document it** (e.g., in the relevant ADR or `IMPLEMENTATION_PLAN.md`). Ask the user only when a decision materially affects architecture, security, cost, or scope.
16. **Explain, don't just generate.** For each phase, cover: what's being built, why enterprises need it, how it works internally, relevant patterns, key files, alternatives/trade-offs, how to run it, how to test it, and how to explain it in a Senior AI Engineer interview. The user has deep C#/.NET/Python/FastAPI/enterprise-architecture background — skip beginner framing on general software engineering, go deep on AI-specific concepts (evaluation metrics, embeddings, RAG internals, LLM-judge behavior).
17. **Never present LLM confidence values as calibrated probabilities**, and never claim temperature-zero guarantees deterministic output.
18. **Security is not deferred entirely to Phase 8.** Basic input validation, auth, and document access control are introduced as soon as the relevant feature exists (Phase 1-2), hardened and tested fully in Phase 8.
19. **`monkeypatch.delenv("OPENAI_API_KEY")` is not sufficient to guarantee a credential-free test.** This project's `Settings` reads `backend/.env` as a file-based source independent of `os.environ` (pydantic-settings' `env_file=...`); a real environment variable overrides a `.env` file value, but an *absent* one does not. Any test fixture that needs to guarantee "no live credentials" must `monkeypatch.setenv(KEY, "")` (an explicit, real, empty value - falsy, same as `None` everywhere this codebase checks `if settings.x:`), never just `delenv`. Found the hard way in Phase 4 (ADR 0008) when a real key left in `.env` for a manual live test silently made tests make paid API calls - verify the fix actually works (`get_settings().openai_api_key` is falsy) before trusting it, don't assume.

## Current state

See `PROJECT_STATUS.md`. As of this writing: **Phase 6 (Experimentation and Regression) implemented and live-verified end-to-end through the real containerized stack against the full 100-case dataset. An experiment is a `Settings` config override, not a new execution engine - it reuses Phase 3's `EvaluationService` and tags the resulting rows with `experiment_id`. The regression gate (absolute floor / relative-regression / per-category high-risk rules) is proven both by a synthetic pure-function fixture and by a real `retrieval_top_k=1` regression caught live. Two real bugs were found and fixed by actually running it: a container-path bug (`DATASETS_DIR` never got Phase 2's `POLICIES_DIR` fix, so `/evaluations` had silently never worked through the containerized API before now) and a threshold-calibration gap (the first regression-simulation attempt didn't move any gated metric; fixed by picking a more effective degraded config and adding the metrics that actually caught it). A genuine, unflattering finding: the mock LLM provider has no real prompt-injection defense or unanswerable-question judgment - every mock-provider configuration, including baseline, fails the high-risk gate on those two categories. Phase 7 not started.**

## Deployment scope

This is a portfolio/learning POC, not a production service - nothing in it needs to run on a real server. Docker Compose (local) is the primary, and for most phases the *only*, target. Any actual cloud deployment (Phase 9's optional Terraform/AWS ECS) requires explicit user approval before any spend, same as CLAUDE.md rule 7. When a phase's purpose is to demonstrate an architecture pattern (e.g. Phase 5's outbox + idempotent retry), "demonstrate it works locally" is the acceptance bar, not "operate it continuously somewhere."

## Repository map

See `backend/README.md`, `frontend/README.md`, `data/README.md`, `scripts/README.md`, `docs/README.md` for what lives where and which phase introduces it.
