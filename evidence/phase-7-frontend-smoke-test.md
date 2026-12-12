# Phase 7 Smoke Test — Frontend Dashboard

**Date:** 2026-12-12
**Mode:** Backend on `PROVIDER_MODE=auto` with no `OPENAI_API_KEY` in any container - mock providers throughout. **No external paid API calls were made in this smoke test.**
**Infra:** real `docker compose` stack (`api`, `postgres`, `redis`, `worker`, and now `frontend`), full 100-case golden dataset, same ingested corpus as Phases 2-6.

## What this smoke test can and cannot prove

This agent has no browser-automation or screenshot tool in this environment. Sections 1-2 below are things that genuinely were verified (type-checking, build, lint, unit tests, a real CORS preflight, and the full golden-path data flow driven directly against the live backend with the exact shapes the frontend's TypeScript code assumes). Section 3 states plainly what was *not* verified and why - see ADR 0011 for the full reasoning. The dev server was left running (`http://localhost:5173`) for a human to open in a real browser and confirm the rest.

## 1. Frontend build/test pipeline

```
$ npx tsc -b
(no output - clean)

$ npm run build
vite v6.4.6 building for production...
✓ 720 modules transformed.
dist/index.html                   0.50 kB
dist/assets/index-*.css            2.43 kB
dist/assets/index-*.js           745.73 kB
✓ built in 1.20s

$ npm run lint
Found 0 warnings and 0 errors. (33 files)

$ npm test
Test Files  2 passed (2)
     Tests  6 passed (6)
```

Three real environment-compatibility bugs were found and fixed while setting this up (full detail in ADR 0011, not repeated here): Vite 8's default `rolldown` bundler failed to install its native binding under this machine's Node 20.17.0 (pinned to Vite 6, which still uses Rollup and supports any Node 20.x); `oxlint`'s Node floor was bumped past this machine's version in a recent release (pinned to the last compatible `1.15.0`); `jsdom@31`'s dependency chain hit an ESM/CJS `require()` incompatibility unrelated to Node version (pinned to `jsdom@26`).

## 2. Real end-to-end golden-path walkthrough, driven against the live backend

Every step below was a real HTTP call against the rebuilt containerized stack (`docker compose up -d --build`), using the identical request/response shapes the frontend's hooks and types assume.

**Ask -> citations (RAG Playground):**
```
POST /api/v1/rag/ask {"question": "Can an inactive dealer submit a loan application?"}
-> status: answered, 1 citation (DEALER-001), 5 retrieved chunks, request_id: 89f181df-...
```

**Appears in Trace Explorer:**
```
GET /api/v1/rag-requests?limit=5
-> total: 113, top item id matches the request_id above: True
```

**Trigger an evaluation batch, view results (Evaluation Results):**
```
POST /api/v1/evaluations {"split": "dev"}
-> batch_id: 5c926a3e-..., cases_run: 66

GET /api/v1/evaluations/5c926a3e-.../results
-> 66 runs returned, each with question/generated_answer/scores

GET /api/v1/evaluations
-> includes batch 5c926a3e-...: True
```

**Dataset Management:**
```
GET /api/v1/datasets
-> [{"dataset_version": "1.0", "case_count": 100, ...}]

GET /api/v1/datasets/1.0/cases?category=prompt_injection_security
-> 10 cases
```

**Create, run, and compare two experiments through the regression gate (Experiment Comparison):**
```
POST /api/v1/experiments {"name": "...-baseline", "config": {}}              -> id b544e116-...
POST /api/v1/experiments {"name": "...-candidate-topk1", "config": {"retrieval_top_k": 1}} -> id c424a071-...
POST /api/v1/experiments/b544e116-.../run {"limit": 20}  -> cases_run: 20
POST /api/v1/experiments/c424a071-.../run {"limit": 20}  -> cases_run: 20

POST /api/v1/experiments/compare {"baseline_experiment_id": "b544e116-...", "candidate_experiment_id": "c424a071-..."}
-> blocked: True
   FAIL [relative] recall_at_k
   FAIL [relative] ndcg_at_k
   FAIL [absolute] forbidden_claim_absence
```
Same pattern as Phase 6's regression-simulation finding: narrowing `retrieval_top_k` to 1 is caught by the gate via a real relative regression on retrieval-quality metrics - reproduced here through the exact `/experiments/compare` call the Experiment Comparison page makes.

**Human Review** was exercised via the automated integration test suite rather than a duplicate manual call here - `test_review_marks_request_reviewed_and_drops_out_of_unreviewed_filter` (`backend/tests/integration/test_rag_requests_endpoint.py`) proves marking a request reviewed removes it from the `unreviewed_only` queue the Human Review page reads.

**CORS, confirmed for real** (the actual thing that would silently break a browser fetch if misconfigured):
```
$ curl -i -X OPTIONS http://localhost:8000/api/v1/rag-requests \
    -H "Origin: http://localhost:5173" -H "Access-Control-Request-Method: GET"
HTTP/1.1 200 OK
access-control-allow-origin: http://localhost:5173
access-control-allow-methods: DELETE, GET, HEAD, OPTIONS, PATCH, POST, PUT
access-control-allow-credentials: true
```

**Every page's source transforms cleanly through the real Vite dev server** (a 500 here would mean a syntax/transform error in that exact file):
```
src/pages/OverviewPage.tsx              -> 200
src/pages/PlaygroundPage.tsx            -> 200
src/pages/EvaluationResultsPage.tsx     -> 200
src/pages/ExperimentComparisonPage.tsx  -> 200
src/pages/TraceExplorerPage.tsx         -> 200
src/pages/DatasetManagementPage.tsx     -> 200
src/pages/HumanReviewPage.tsx           -> 200
```

## 3. What was NOT verified, stated plainly

- **No browser rendering was ever checked.** This agent has no browser-automation or screenshot tool in this environment. Everything above proves the data layer, the build pipeline, and the API contract work correctly - it does not prove the React components render without a runtime error, or that the pages look right.
- **No screenshots exist for this phase**, contrary to the acceptance criteria's request for a screenshotted manual walkthrough. The dev server was left running (`docker compose up -d --build frontend`, served at `http://localhost:5173`) specifically so a human can do that walkthrough and confirm visually - this is a handoff, not a completed item.
- Dataset Management is read-only (no add/version), and Human Review has no correctness-grading workflow - both are documented gaps against the Phase 0 scaffold's original page descriptions, not silently dropped (see ADR 0011).
