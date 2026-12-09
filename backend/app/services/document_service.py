"""Document ingestion, reindexing, and deactivation (spec FR-01), backed by
PostgreSQL via `app.repositories.document_repository`.

Idempotency: re-ingesting an unchanged file (same document_id, policy_version,
and content hash) is a no-op (`status="unchanged"`). A changed file under the
same (document_id, policy_version) replaces that version's chunks rather than
accumulating stale ones. A new policy_version creates a new version row - the
original is left exactly as its own frontmatter `status` says (e.g.
`superseded`), never silently flipped.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.database.models import DocumentChunkORM, DocumentVersionORM
from app.domain.models import DocumentMetadata
from app.providers.base import EmbeddingProvider
from app.rag.chunking.sectioning import split_into_sections
from app.rag.ingestion.parser import iter_corpus_files, parse_document
from app.repositories import document_repository as repo


@dataclass(frozen=True)
class IngestResult:
    document_id: str
    policy_version: str
    status: str  # "created" | "updated" | "unchanged"
    chunk_count: int


class DocumentIngestionService:
    def __init__(self, session: Session, embedding_provider: EmbeddingProvider) -> None:
        self._session = session
        self._embedding_provider = embedding_provider

    def ingest_file(self, path: Path) -> IngestResult:
        metadata, body, content_hash = parse_document(path)
        existing = repo.get_version_by_natural_key(
            self._session, metadata.document_id, metadata.policy_version
        )

        if existing is not None and existing.content_hash == content_hash:
            return IngestResult(
                metadata.document_id, metadata.policy_version, "unchanged", len(existing.chunks)
            )

        repo.get_or_create_document(self._session, metadata.document_id, metadata.policy_category)
        sections = split_into_sections(body)
        embeddings = self._embedding_provider.embed(sections) if sections else []

        if existing is not None:
            for chunk in list(existing.chunks):
                self._session.delete(chunk)
            self._apply_metadata(existing, metadata, content_hash)
            version = existing
            status = "updated"
        else:
            version = DocumentVersionORM(
                document_id=metadata.document_id,
                policy_version=metadata.policy_version,
                title=metadata.title,
                effective_date=metadata.effective_date,
                expiration_date=metadata.expiration_date,
                lending_partner=metadata.lending_partner,
                access_classification=metadata.access_classification.value,
                status=metadata.status.value,
                source_filename=metadata.source_filename,
                content_hash=content_hash,
            )
            self._session.add(version)
            self._session.flush()
            status = "created"

        for index, (section_text, embedding) in enumerate(zip(sections, embeddings, strict=True)):
            self._session.add(
                DocumentChunkORM(
                    id=f"{metadata.document_id}-v{metadata.policy_version}-C{index + 1:02d}",
                    document_version_id=version.id,
                    chunk_index=index,
                    text=section_text,
                    embedding=embedding,
                    embedding_model=self._embedding_provider.model_name,
                )
            )
        self._session.flush()
        return IngestResult(metadata.document_id, metadata.policy_version, status, len(sections))

    @staticmethod
    def _apply_metadata(
        version: DocumentVersionORM, metadata: DocumentMetadata, content_hash: str
    ) -> None:
        version.title = metadata.title
        version.effective_date = metadata.effective_date
        version.expiration_date = metadata.expiration_date
        version.lending_partner = metadata.lending_partner
        version.access_classification = metadata.access_classification.value
        version.status = metadata.status.value
        version.source_filename = metadata.source_filename
        version.content_hash = content_hash

    def ingest_directory(self, documents_dir: Path) -> list[IngestResult]:
        return [self.ingest_file(path) for path in iter_corpus_files(documents_dir)]

    def reindex_document(self, document_id: str) -> int:
        """Recomputes embeddings for every existing chunk of every version
        of a document - e.g. after an embedding model change. Does not
        re-parse the source file; that's `ingest_file`'s job.
        """
        document = repo.get_document(self._session, document_id)
        if document is None:
            raise ValueError(f"Unknown document_id: {document_id}")
        total = 0
        for version in document.versions:
            chunks = repo.get_chunks_for_version(self._session, version.id)
            if not chunks:
                continue
            embeddings = self._embedding_provider.embed([chunk.text for chunk in chunks])
            for chunk, embedding in zip(chunks, embeddings, strict=True):
                chunk.embedding = embedding
                chunk.embedding_model = self._embedding_provider.model_name
            total += len(chunks)
        self._session.flush()
        return total

    def deactivate_document(self, document_id: str) -> int:
        return repo.set_deactivated(self._session, document_id, is_deactivated=True)

    def reactivate_document(self, document_id: str) -> int:
        return repo.set_deactivated(self._session, document_id, is_deactivated=False)
