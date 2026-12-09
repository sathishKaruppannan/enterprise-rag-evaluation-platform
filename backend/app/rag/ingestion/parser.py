"""Document parsing shared by the Phase 1 in-memory retriever and the
Phase 2 persistent ingestion pipeline, so both read the same synthetic
corpus format exactly one way.

Supports Markdown and plain text files with a YAML frontmatter block (our
entire current corpus). JSON and PDF formats named in spec FR-01 are not
yet implemented - there are no JSON/PDF documents in the corpus to parse,
and adding untested format handlers for formats we can't exercise would be
exactly the kind of half-finished implementation CLAUDE.md asks us to avoid.
This is tracked as a known limitation in PROJECT_STATUS.md, to be picked up
when such documents actually exist.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from app.domain.models import AccessClassification, DocumentMetadata, DocumentStatus

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)
SUPPORTED_EXTENSIONS = (".md", ".txt")


def _as_date(value: Any) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def compute_content_hash(raw_text: str) -> str:
    """Hash of the full file content (frontmatter + body), used for
    duplicate detection at ingestion time - re-ingesting an unchanged file
    is a no-op.
    """
    return hashlib.sha256(raw_text.encode("utf-8")).hexdigest()


def parse_document(path: Path) -> tuple[DocumentMetadata, str, str]:
    """Returns (metadata, body_text, content_hash) for one corpus file."""
    raw = path.read_text(encoding="utf-8")
    match = _FRONTMATTER_RE.match(raw)
    if not match:
        raise ValueError(f"{path} is missing YAML frontmatter")
    front_matter, body = match.group(1), match.group(2)
    data = yaml.safe_load(front_matter)

    expiration = data.get("expiration_date")
    metadata = DocumentMetadata(
        document_id=data["document_id"],
        title=data["title"],
        policy_category=data["policy_category"],
        policy_version=str(data["policy_version"]),
        effective_date=_as_date(data["effective_date"]),
        expiration_date=None if expiration in (None, "null") else _as_date(expiration),
        lending_partner=data.get("lending_partner") or None,
        access_classification=AccessClassification(data["access_classification"]),
        status=DocumentStatus(data["status"]),
        source_filename=path.name,
    )
    return metadata, body.strip(), compute_content_hash(raw)


def iter_corpus_files(documents_dir: Path) -> list[Path]:
    paths = [path for ext in SUPPORTED_EXTENSIONS for path in Path(documents_dir).glob(f"*{ext}")]
    return sorted(set(paths))
