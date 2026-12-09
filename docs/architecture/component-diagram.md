# Component Diagram (Backend Module Boundaries)

```mermaid
flowchart LR
    subgraph API[app/api/v1]
        DOCS_EP[documents]
        RAG_EP[rag]
        EVAL_EP[evaluations]
        DS_EP[datasets]
        EXP_EP[experiments]
        OBS_EP[observability]
        FB_EP[feedback]
    end

    subgraph SERVICES[app/services]
        DOC_SVC[Document Service]
        RAG_SVC[RAG Orchestration Service]
        EVAL_SVC[Evaluation Service]
        EXP_SVC[Experiment Service]
    end

    subgraph RAG_MOD[app/rag]
        ING[ingestion]
        CHUNK[chunking]
        EMBD[embeddings]
        RETR[retrieval]
        GEN[generation]
    end

    subgraph EVAL_MOD[app/evaluation]
        RAGAS_MOD[ragas]
        DET[deterministic]
        DSETS[datasets]
        EXPS[experiments]
        REGR[regression]
    end

    subgraph SUPPORT[Cross-cutting]
        PROV[app/providers]
        OBSM[app/observability]
        GUARD[app/guardrails]
        REPO[app/repositories]
        DBM[app/database]
        WORK[app/workers]
    end

    DOCS_EP --> DOC_SVC --> ING
    ING --> CHUNK --> EMBD --> REPO
    RAG_EP --> RAG_SVC
    RAG_SVC --> RETR --> REPO
    RAG_SVC --> GEN --> PROV
    RAG_SVC --> GUARD
    RAG_SVC --> OBSM
    RAG_SVC --> REPO

    EVAL_EP --> EVAL_SVC
    EVAL_SVC --> WORK
    WORK --> RAGAS_MOD
    WORK --> DET
    WORK --> REPO
    WORK --> OBSM

    DS_EP --> DSETS
    EXP_EP --> EXP_SVC --> EXPS --> REGR
    OBS_EP --> OBSM
    FB_EP --> REPO

    REPO --> DBM
```

Dependency direction is inward: `api` depends on `services`, `services` depend on `rag`/`evaluation`/`repositories`, and cross-cutting modules (`providers`, `observability`, `guardrails`) are depended upon, not dependents — no cycle back into `api` or `services`.
