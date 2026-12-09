# Project Status

**Last updated:** 2026-12-09
**Current phase:** Phase 0 — Planning and Architecture — **complete, pending user approval to begin Phase 1**

## Phase Progress

| Phase | Status |
|---|---|
| 0 — Planning and Architecture | Done |
| 1 — Baseline RAG Application | Not started |
| 2 — Persistent RAG and Document Management | Not started |
| 3 — Evaluation Framework | Not started |
| 4 — Observability | Not started |
| 5 — Asynchronous Evaluation | Not started |
| 6 — Experimentation and Regression | Not started |
| 7 — Frontend Dashboard | Not started |
| 8 — Security and Reliability | Not started |
| 9 — Deployment and Portfolio Readiness | Not started |

## Definition of Done Checklist (spec §18)

- [ ] 1. Application starts locally using documented commands.
- [ ] 2. Docker Compose starts required infrastructure.
- [ ] 3. Synthetic policy documents can be ingested.
- [ ] 4. Users can ask questions and receive grounded answers with validated citations.
- [ ] 5. PostgreSQL persists request and evaluation data.
- [ ] 6. RAGAS evaluation can execute with valid provider credentials.
- [ ] 7. Deterministic evaluation works without external AI credentials.
- [ ] 8. LangSmith integration implemented and tested.
- [ ] 9. Langfuse integration implemented and tested.
- [ ] 10. Asynchronous evaluation works.
- [ ] 11. Evaluation jobs support retry and idempotency.
- [ ] 12. Experiments can compare RAG configurations.
- [ ] 13. Regression checks can block degraded candidates.
- [ ] 14. Dashboard displays actual persisted results.
- [ ] 15. Security boundaries are enforced and tested.
- [ ] 16. Automated tests pass.
- [ ] 17. CI/CD workflows are functional.
- [ ] 18. Documentation is complete.
- [ ] 19. Execution evidence is reproducible.
- [ ] 20. Remaining limitations are clearly documented.

## Phase 0 Summary

Delivered: `IMPLEMENTATION_PLAN.md`, `CLAUDE.md`, this file, 6 ADRs (`docs/adr/`), 6 architecture diagrams (`docs/architecture/`), full repository scaffold per spec §10, `.gitignore`, `.env.example`, `LICENSE` (MIT), root `README.md`, git repository initialized and pushed to a public GitHub repo under the user's personal account.

Key decisions made this phase:
- Python 3.12 pinned (Langfuse v5 requires ≥3.11; headroom within spec's allowed 3.12/3.13 range).
- `ragas==0.4.4` requires an explicit `langchain-community<0.4,>=0.3.31` pin to avoid a known broken-import issue (ADR 0003).
- `pgvector-python>=0.5.0` (breaking release: list-based vector columns, no `pgvector.utils`).
- Modular monolith, not microservices (ADR 0001); pgvector over managed vector DB (ADR 0002); shared observability abstraction over LangSmith/Langfuse (ADR 0004); transactional outbox + Celery for async evaluation (ADR 0005); deterministic + LLM-judge evaluation combined (ADR 0006).

No application code written yet — by design, per spec §22/§17 Phase 0 scope.

## Known Limitations (as of Phase 0)

- Dependency versions in ADR 0003 are current as of Dec 2026 research; must be re-verified at Phase 1 lock time.
- No live LLM/LangSmith/Langfuse verification has occurred yet (nothing to verify — no integration code exists).
- Cost estimates in `IMPLEMENTATION_PLAN.md` are rough projections, not measured figures; real numbers land in `evidence/` starting Phase 3.

## Next Step

Awaiting user review/approval of this Phase 0 summary before starting Phase 1 (Baseline RAG Application).
