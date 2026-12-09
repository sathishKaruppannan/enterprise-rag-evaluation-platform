# Document Ingestion Sequence Diagram

```mermaid
sequenceDiagram
    actor Engineer as AI Engineer / Admin
    participant API as POST /api/v1/documents
    participant Parse as Parser (TXT/MD/PDF/JSON)
    participant Hash as Content Hash
    participant Chunk as Chunker
    participant Embed as Embedding Provider
    participant DB as PostgreSQL + pgvector

    Engineer->>API: upload document + metadata (policy category, version, effective/expiration dates, lending partner, access classification)
    API->>Parse: parse content by file type
    Parse-->>API: normalized text + extracted metadata
    API->>Hash: compute content hash
    Hash-->>API: hash
    API->>DB: check hash against existing documents (duplicate detection)
    alt duplicate found
        DB-->>API: existing document id
        API-->>Engineer: 409 / no-op (document unchanged)
    else new or new version
        API->>Chunk: split into chunks (configurable size/overlap)
        Chunk-->>API: chunk list
        API->>Embed: embed each chunk (cache by content hash + model id)
        Embed-->>API: chunk embeddings
        API->>DB: persist document version, chunks, embeddings (one transaction)
        API-->>Engineer: 202 Accepted {document_id, version, status: indexed}
    end
```

Reindexing (`POST /documents/{id}/reindex`) and deactivation (`POST /documents/{id}/deactivate`) follow the same persistence path without re-parsing unchanged content.
