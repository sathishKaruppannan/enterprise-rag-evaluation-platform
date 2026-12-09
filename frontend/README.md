# Frontend

React + TypeScript + Vite AI operations and evaluation dashboard (not a chatbot-only UI).
Status: **scaffolded in Phase 0, no code yet.** Introduced in Phase 7.

## Planned pages (Phase 7)

- **Overview** — request volume, error rate, quality metrics, cost/latency percentiles, time-series + filters.
- **RAG Playground** — ask questions, pick retrieval config, inspect citations/scores/timing, trigger evaluation.
- **Evaluation Results** — per-case reference vs. generated answers, metric scores, failure reasons.
- **Experiment Comparison** — baseline vs. candidate metrics, config diff, regression/release-gate status.
- **Trace Explorer** — request timeline, nested spans, durations, external trace links.
- **Dataset Management** — view/filter/add/version golden dataset cases.
- **Human Review** — reviewer workflow for correctness, missing info, unsupported claims, versioned corrections.

## Module map

| Path | Purpose |
|---|---|
| `src/api/` | Typed API client (generated or hand-written) against backend `v1` routes |
| `src/components/` | Shared UI components |
| `src/features/` | Feature-sliced modules (playground, evaluations, experiments, traces, datasets, review) |
| `src/hooks/` | TanStack Query hooks, shared logic |
| `src/pages/` | Route-level page components |
| `src/types/` | Shared TypeScript types mirroring backend Pydantic schemas |
| `tests/` | Vitest unit tests; Playwright E2E lives alongside or in `backend/tests/e2e` per final decision in Phase 7 |

All dashboard metrics must read from real persisted backend data; any seeded demo data must be clearly labeled as synthetic.
