# ADR 0011: Frontend Stack, Dependency Pins, and Verification Limits (Phase 7)

## Status
Accepted

## Context
Phase 7 builds the React + TypeScript + Vite dashboard scaffolded (empty) in Phase 0. Two things shaped this phase more than the page designs themselves: this machine's Node version is older than several packages' current "latest" release expects, and the agent building this has no browser-automation tool - both needed explicit, documented handling rather than being papered over.

## Decisions

**Hand-written types and a hand-written fetch client, no codegen, no axios.** `src/types/*.ts` mirror the backend's Pydantic schemas field-for-field, by hand. The API surface (7 routers, ~20 endpoints) is small enough that this is easier to keep honest than generating a client from an OpenAPI spec would be to keep wired up correctly, and a ~70-line `fetch` wrapper (`src/api/client.ts`) covers everything axios would have, without a dependency whose only job is JSON + headers.

**Dependency versions are pinned below "latest" where this machine's actual Node version (20.17.0) can't run the latest release** - found empirically, not assumed:
- `vite`: pinned `^6.4.6`, not the current `latest` (8.4.2). Vite 7 and 8 both raised their Node floor to `^20.19.0 || >=22.12.0`; this machine is on 20.17.0. Vite 8 additionally defaults to the `rolldown` bundler, whose platform-specific native binding failed to install under this Node version (`Cannot find native binding` - a real, reproduced failure, not a guess) even after the `npm`-optional-deps workaround the error message itself suggests. Vite 6 uses the traditional Rollup bundler and declares `^20.0.0` (any Node 20.x) - works cleanly.
- `oxlint`: pinned to the exact `1.15.0` (the last version before its Node floor also became `^20.19.0`), for the same native-binding reason.
- `jsdom`: pinned `^26.1.0`, not `latest` (31.2.0). jsdom 31's `html-encoding-sniffer` dependency pulls in `@exodus/bytes`, which is ESM-only and breaks when `html-encoding-sniffer` `require()`s it (`ERR_REQUIRE_ESM`) - unrelated to this machine's Node version, a real upstream incompatibility in that dependency chain, reproduced directly.
- `vitest`: pinned `^4.1.12`, not `latest` (5.1.2, which requires Node `^22.12.0`).
- `@testing-library/jest-dom`: pinned `^7.0.1`, not `latest` (8.0.0, whose `vitest` peer range is `>=5 <6` - incompatible with the pinned `vitest@4`).

Each of these was found by actually running `npm install` and the relevant command, reading the real error, and fixing it - not predicted from a changelog. `typescript@7.0.2` (`latest`, the Go-rewrite line) and `react@19.3.1`/`vite-plugin-react@4.7.0` needed no pin - they're independent of Vite's bundler choice and this machine's Node floor.

**No UI component library.** Plain CSS (`src/index.css`), ~200 lines. Seven pages with tables, forms, and one chart don't need a design system; adding one would be the kind of speculative dependency CLAUDE.md rule 13 already rules out for this project.

**`app/rag/factory.py`-style reuse extends to the frontend's data layer**: every page reads through the same small set of hooks (`src/hooks/`) wrapping TanStack Query, which wrap `src/api/*.ts` functions, which all go through the one `client.ts` fetch wrapper - one place that attaches `X-API-Key` and parses error bodies, not seven.

**Dataset Management is read-only this phase.** The Phase 0 scaffold's `frontend/README.md` described "view/filter/add/version" cases; only view/filter shipped. The dataset is deliberately file-based (`app/evaluation/datasets/loader.py`), and building live editing would mean moving it into the database first - a real feature, not a quick addition, and not required by this phase's actual acceptance criteria (the golden-path walkthrough never edits a case). Documented as a gap, not silently dropped.

**Human Review is a review-logging page, not a correctness-grading workflow.** `reviewed_by` is free text, not an authenticated identity (that's Phase 8's RBAC); marking something "reviewed" records who looked at it and when, nothing stronger. A full reviewer workflow (flag specific errors, versioned corrections) is future scope.

## Verification limits - stated plainly, not glossed over

This agent has no browser-automation or screenshot tool available in this environment. What was actually verified:
- `tsc -b` (strict: `noUnusedLocals`, `noUnusedParameters`, `erasableSyntaxOnly`) - clean.
- `vite build` - succeeds, produces a working bundle.
- `oxlint` - 0 warnings, 0 errors.
- `vitest run` - 6 tests passing (`src/api/client.ts`'s query/body/error handling; `StatusBadge` rendering), using a mocked `fetch`, no network.
- Every page's source file fetched from the running Vite dev server returns `200` (not a 500 transform error) - confirmed for all 7 pages plus `main.tsx`/`App.tsx`.
- CORS confirmed for real: an `OPTIONS` preflight from `Origin: http://localhost:5173` against the live backend returns `access-control-allow-origin: http://localhost:5173` and the expected methods/headers.
- The full golden-path data flow (ask -> citations persisted -> appears in Trace Explorer's list -> trigger an evaluation batch -> read its results -> create two experiments -> run both -> compare through the regression gate) was driven end-to-end against the real backend via direct HTTP calls using the exact same request/response shapes the frontend's TypeScript types and hooks assume - see `evidence/phase-7-frontend-smoke-test.md`.

What was **not** verified, because no tool exists in this environment to do it: that the React app actually renders without a runtime console error in a real browser, that the pages visually look correct, and the manual-walkthrough screenshots the acceptance criteria ask for. The dev server (`docker compose up -d --build frontend`, or `cd frontend && npm run dev`) was left running for the user to open in their own browser and confirm visually - this is flagged to the user explicitly, not silently skipped.

## Alternatives Considered
- **Generate a TypeScript client from the FastAPI OpenAPI schema**: rejected for this phase's scale - 20 endpoints by hand is less effort than wiring up and maintaining a codegen step, and hand-written types make a schema drift (e.g. a renamed field) a compile error at the exact call site, not a regenerated file silently out of sync until someone remembers to run it.
- **Pin every dependency to "latest" and fight the installer**: rejected - this machine's real Node version is a fact, not a preference; pinning down to a version this environment can actually run is the same discipline as ADR 0003's `ragas`/`langchain-community` pin, applied to the frontend.
