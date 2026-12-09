# ADR 0003: Dependency Version Strategy

## Status
Accepted — findings verified via web search Dec 2026; **must be re-verified against official docs/changelogs immediately before Phase 1's `uv lock`**, since AI-tooling package versions move quickly (ragas alone had a 10-month gap between patch releases).

## Context
The spec requires verifying current SDK documentation and compatibility between Python, RAGAS, LangChain, LangSmith, and Langfuse before implementation, and avoiding deprecated APIs or invented methods. A naive `pip install` of this stack is known to break (see below).

## Findings (Dec 2026)

| Package | Latest verified | Compatibility notes |
|---|---|---|
| `ragas` | `0.4.4` (Nov 2026) | Requires Python ≥3.9. **Breaks on import** with `langchain-community >= 0.4.2` because that line removed a VertexAI chat-model module `ragas` still imports. |
| `langchain-community` | — | Must be pinned `<0.4,>=0.3.31` to keep `ragas` importable. |
| `langfuse` (Python SDK) | `5.3.0` (Dec 2026) | Requires Python ≥3.11 and Langfuse Cloud/self-hosted ≥4.59.0. v2 client API (`trace()`, `span()`, `generation()`) is deprecated — the observability adapter must use only the current v5 client surface. |
| `langsmith` | `0.16.5` (Dec 2026) | No known conflicts found at research time. |
| `pgvector` (Python) | `>=0.5.0` (breaking release, Jul 2026) | Requires Python ≥3.10. Dropped the NumPy dependency; vector columns now return plain Python `list` for SQLAlchemy/Django/SQLModel/Peewee (not `pgvector.Vector`); `pgvector.utils` was removed — model/repository code must not import it. |

## Decision
1. Pin the backend to **Python 3.12** (above Langfuse's 3.11 floor, within the spec's allowed 3.12/3.13 range, managed via `uv` independent of system Python).
2. Pin `ragas==0.4.4` with an explicit `langchain-community>=0.3.31,<0.4` constraint in `pyproject.toml`.
3. Use `langfuse>=5.3,<6` against its current (v5) client API exclusively.
4. Use `pgvector>=0.5,<0.6` and write SQLAlchemy models expecting `list[float]` vector columns, not `pgvector.Vector` or `pgvector.utils`.
5. Generate and commit `backend/uv.lock` in Phase 1 after resolving the above, and re-run the compatibility check at that time (official docs + a clean `uv sync` + `import ragas` / `import langfuse` smoke test) before writing any code against these SDKs.
6. Document any further compatibility surprises found during Phase 1 lock as an addendum to this ADR rather than a silent workaround.

## Consequences
- Slightly more verbose dependency constraints than "just install latest," but avoids a known broken-import failure mode discovered during research.
- Minimum Python bumped to 3.12, which is compatible with every other verified constraint above.
- This ADR will need a follow-up entry once Phase 1 actually locks dependencies, since versions may have moved again by then.
