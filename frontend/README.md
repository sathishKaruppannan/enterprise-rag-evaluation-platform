# Frontend

React + TypeScript + Vite AI operations and evaluation dashboard (not a chatbot-only UI).
Status: **Phase 7 implemented.** All 7 planned pages read live from the backend API - no
hardcoded demo numbers anywhere. See `../docs/adr/0011-frontend-stack-and-verification-limits.md`
for the dependency-version findings and, importantly, what this phase could and couldn't verify
in this environment (no browser-automation tool was available - see that ADR and
`../evidence/phase-7-frontend-smoke-test.md` before trusting a claim of "it works" beyond what
was actually checked).

## Pages

- **Overview** (`/`) — request volume, avg. duration/cost, items needing review, batch/experiment
  counts, a recent-duration chart. Computed over the most recent 50 requests (no dedicated stats
  endpoint exists), not a true all-time aggregate - labeled as such on the page.
- **RAG Playground** (`/playground`) — ask a question via `POST /rag/ask`, see the answer,
  status, citations, retrieved chunks, and token counts exactly as returned.
- **Evaluation Results** (`/evaluations`) — run a batch, list batches, drill into per-case scores.
- **Experiment Comparison** (`/experiments`) — create a config-override experiment, run it,
  compare two completed experiments through the regression gate (absolute/relative/high-risk
  rules, per ADR 0010).
- **Trace Explorer** (`/traces`) — list `rag_requests` with timing/cost/trace id, inspect one in
  full detail.
- **Dataset Management** (`/datasets`) — view/filter golden-dataset versions and cases.
  **Read-only this phase** - the Phase 0 scaffold described "add/version" too; the dataset stays
  file-based by design (see `backend/app/evaluation/datasets/loader.py`), so live editing would
  require moving it into the database first. Documented as a gap, not silently dropped.
- **Human Review** (`/review`) — the queue of requests needing review, and a "mark reviewed"
  action. `reviewed_by` is a free-text label, not a real authenticated user (full RBAC is
  Phase 8); there's no correctness-grading/correction workflow yet, just review-logging.

## Module map

| Path | Purpose |
|---|---|
| `src/api/` | Hand-written `fetch` client (`client.ts`) + one file per backend router, mirroring its endpoints exactly |
| `src/components/` | `Layout` (nav shell), `StatusBadge`, `QueryState` (shared loading/error/empty rendering) |
| `src/hooks/` | TanStack Query hooks, one file per backend router, wrapping `src/api/` |
| `src/pages/` | The 7 route-level pages above |
| `src/types/` | TypeScript types mirroring backend Pydantic schemas field-for-field |
| `tests/` | Vitest + Testing Library - `apiClient.test.ts`, `StatusBadge.test.tsx` |

No `src/features/` feature-slicing (planned in the Phase 0 scaffold) - 7 pages is small enough
that api/hooks/pages/types split by *backend router* is simpler and just as navigable; adding a
second axis of organization on top would be the speculative structure CLAUDE.md rule 13 already
rules out. No UI component library either - plain CSS (`src/index.css`), ~200 lines.

## Running it

```bash
# Option A: full stack via Docker Compose (recommended)
docker compose up -d --build        # from the repo root
# -> http://localhost:5173

# Option B: standalone, against a backend running elsewhere
cd frontend
cp .env.example .env.local          # override VITE_API_BASE_URL/VITE_API_KEY if needed
npm install
npm run dev                         # -> http://localhost:5173
```

The backend must have `CORS_ORIGINS` including `http://localhost:5173` (the default) for the
browser to be allowed to call it - already set in `backend/app/core/config.py` and
`docker-compose.yml`.

```bash
npm run build   # tsc -b && vite build
npm run lint    # oxlint
npm test        # vitest run
```

See `../docs/adr/0011-frontend-stack-and-verification-limits.md` for why several dependencies are
pinned below their "latest" npm version - found by actually running `npm install` on this
machine's Node version, not assumed from changelogs.
