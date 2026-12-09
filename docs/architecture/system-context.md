# System Context Diagram

```mermaid
flowchart TD
    U[Business User or AI Engineer] --> UI[React Dashboard]
    UI --> API[FastAPI Application]

    API --> AUTH[Authentication and Authorization]
    AUTH --> RAG[RAG Orchestrator]

    RAG --> RET[Retrieval Service]
    RET --> EMB[Embedding Provider]
    RET --> VDB[PostgreSQL and pgvector]

    RAG --> CTX[Context Assembly]
    CTX --> LLM[LLM Provider]
    LLM --> VAL[Response and Citation Validation]

    VAL --> API
    VAL --> STORE[Request and Trace Repository]
    STORE --> DB[PostgreSQL]

    STORE --> OUTBOX[Evaluation Outbox]
    OUTBOX --> QUEUE[Redis and Celery]
    QUEUE --> WORKER[Evaluation Worker]

    WORKER --> RAGAS[RAGAS Evaluators]
    WORKER --> CUSTOM[Deterministic Evaluators]
    WORKER --> DB

    RAG --> OBS[Observability Abstraction]
    WORKER --> OBS

    OBS --> LS[LangSmith]
    OBS --> LF[Langfuse]
    OBS --> LOCAL[Local Structured Telemetry]

    API --> EXP[Experiment Management]
    EXP --> QUEUE

    CI[GitHub Actions] --> GATE[Regression Quality Gate]
    GATE --> EXP
```

Two execution paths share this diagram:
- **Online (synchronous)**: `U → UI → API → AUTH → RAG → RET/CTX/LLM → VAL → STORE`. Must stay fast — no LLM-judge evaluation blocks this path.
- **Offline (asynchronous)**: `STORE → OUTBOX → QUEUE → WORKER → RAGAS/CUSTOM → DB`, feeding back into the dashboard and the CI regression gate.

See ADR 0001 (modular monolith), ADR 0002 (pgvector), ADR 0004 (observability abstraction), ADR 0005 (outbox + Celery).
