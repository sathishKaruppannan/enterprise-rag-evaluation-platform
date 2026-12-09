# ADR 0002: pgvector Over a Managed Vector Database

## Status
Accepted

## Context
Persistent semantic retrieval needs a vector index. Options include a managed vector database (Pinecone, Weaviate Cloud, etc.) or `pgvector` inside the PostgreSQL instance we already run for relational data (documents, requests, evaluations, experiments).

## Decision
Use PostgreSQL + `pgvector` as the primary persistent vector store (`pgvector-python >= 0.5.0`, see ADR 0003 for the breaking-change details). Keep a Pinecone adapter as an optional, not-yet-built future extension point, not a current dependency.

## Consequences
- One database to run, back up, and reason about transactionally — document metadata, chunks, embeddings, and relational entities (requests, evaluations) live together, so retrieval filtering by policy effective-date/lending-partner/access-classification is a normal SQL join, not a cross-system join.
- PostgreSQL full-text search lives in the same database, making hybrid search (semantic + keyword) a single-system concern instead of a fan-out to two services.
- Avoids a second paid external dependency and its own credential/cost management, consistent with "local development must be possible without AWS" and without requiring a vector-DB account.
- Trade-off accepted: pgvector's ANN performance and feature set (e.g., advanced quantization, managed scaling) lag purpose-built vector databases at very large scale. Not a constraint at this project's corpus size (tens of documents, not millions).

## Alternatives Considered
- **Pinecone**: rejected as the default — adds a second external credential/cost surface for no benefit at this corpus scale. Left as an optional adapter behind the same retrieval interface so it can be swapped in later without touching calling code.
- **In-memory only (NumPy cosine similarity)**: kept as the Phase 1 educational baseline, not the production path — doesn't survive restarts and doesn't scale past a toy corpus.
