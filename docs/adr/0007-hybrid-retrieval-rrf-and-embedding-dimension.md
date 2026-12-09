# ADR 0007: Reciprocal Rank Fusion for Hybrid Retrieval; Fixed Embedding Dimension

## Status
Accepted

## Context
Phase 2 adds two retrieval legs over the persistent corpus: semantic search (pgvector cosine distance) and keyword search (PostgreSQL full-text `ts_rank`). These two scores are not on comparable scales - cosine distance is bounded and roughly continuous, `ts_rank` is an unbounded, corpus- and query-dependent weight - so they cannot be combined by simply averaging or summing raw scores without one leg usually dominating by accident.

Separately, pgvector's `vector` column type requires a fixed dimension at migration time, and the project's embedding providers (live OpenAI `text-embedding-3-small`, and the deterministic `MockEmbeddingProvider`) must produce vectors of that exact width to be stored at all.

## Decision
1. **Hybrid merge via Reciprocal Rank Fusion (RRF).** Each leg (semantic, keyword) is queried independently for its own top-N, and chunks are merged by rank position only: `score = sum(1 / (k + rank))` across whichever leg(s) a chunk appeared in, with the standard smoothing constant `k = 60`. This sidesteps the scale-mismatch problem entirely - only ordinal rank matters, not the underlying score's units - at the cost of discarding the magnitude of how much better one result is than the next. The merged RRF score is then normalized against the result set's own best score so the existing `min_score` threshold (originally tuned for cosine similarity in the Phase 1 in-memory retriever) keeps behaving comparably across both retrieval backends.
2. **Fixed embedding dimension: 1536.** Matches `text-embedding-3-small`'s native output width. `Settings.embedding_dimension` is the single source of truth; the Alembic migration hardcodes `Vector(1536)` to match it (migrations can't read runtime settings), and `MockEmbeddingProvider` takes `dim` as a constructor argument specifically so it can be instantiated at width 1536 wherever it needs to stand in for a pgvector-backed embedding column, while the Phase 1 in-memory retriever (no fixed-width constraint) can still use any dimension.

## Consequences
- Adding a reranking stage (spec FR-02's optional item) later is a natural extension of this same merge point - it would re-score the RRF-merged candidate set, not replace it.
- Changing the live embedding model to one with a different native dimension requires a new migration (new vector column width) and a full re-ingestion (re-embedding) - this is a real operational cost or a managed vector databases also have, not specific to pgvector.
- RRF requires no training or corpus-wide statistics (unlike, say, a learned fusion weight), which keeps it deterministic and testable - the same property that made deterministic evaluation metrics (ADR 0006) attractive.

## Related
Also in Phase 2: a provisional `max_access_classification` parameter on the retrieval layer (`app/repositories/document_repository.py`'s `RetrievalFilters`, `app/rag/retrieval/pgvector_retriever.py`) excludes documents above a caller-specified classification ceiling. This is **not** full RBAC - it is a single explicit parameter the caller passes, proving the retrieval engine itself can enforce a classification boundary (spec FR-02: "do not expose unauthorized documents to the LLM") ahead of Phase 8 wiring it to actual authenticated roles. See `docs/adr/0004-observability-abstraction-langsmith-langfuse.md`'s sibling note and `PROJECT_STATUS.md` for the Phase 8 scope that supersedes this.
