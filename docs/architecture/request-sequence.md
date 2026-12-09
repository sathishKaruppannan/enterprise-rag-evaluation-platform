# Request Sequence Diagram (Online Path)

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI /rag/ask
    participant Guard as Guardrails
    participant Retr as Retrieval Service
    participant VDB as PostgreSQL + pgvector
    participant Gen as Generation Service
    participant LLM as LLM Provider
    participant Val as Response Validator
    participant DB as PostgreSQL
    participant Outbox as Evaluation Outbox
    participant Obs as Observability

    User->>API: POST /api/v1/rag/ask {question}
    API->>Guard: validate input, check auth/role, rate limit
    Guard-->>API: ok
    API->>Obs: start trace (correlation id)
    API->>Retr: retrieve(question, filters)
    Retr->>VDB: semantic + keyword search, metadata filters
    VDB-->>Retr: ranked chunks + scores
    Retr-->>API: retrieved chunks (authorized only)
    API->>Gen: generate(question, context)
    Gen->>LLM: completion request (structured output)
    LLM-->>Gen: answer + citations (raw)
    Gen-->>API: structured response candidate
    API->>Val: validate citations against retrieved chunk ids
    Val-->>API: validated response (status: answered / insufficient_evidence / conflicting_evidence / human_review_required / rejected / error)
    API->>DB: persist request, retrieved chunks, response (one transaction)
    API->>Outbox: write evaluation event (same transaction)
    API->>Obs: end trace, record tokens/cost/latency
    API-->>User: 200 OK {answer, citations, status}
```

Evaluation is deliberately **not** in this diagram's critical path — see `evaluation-sequence.md`.
