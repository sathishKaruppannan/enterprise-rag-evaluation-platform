"""Phase 1/2 baseline chunking: split on markdown `## ` section headers.

This is intentionally simple and deterministic - it matches the structure
every synthetic policy document already uses. Configurable fixed-size/
overlap chunking (spec FR-01's "configurable chunk size and overlap") is a
clearly larger feature (needs tokenizer-aware splitting, overlap windows,
experiment integration in Phase 6) and is deferred rather than half-built
alongside it; this module is the seam where that would plug in later.
"""

from __future__ import annotations

import re

_SECTION_SPLIT_RE = re.compile(r"\n(?=## )")


def split_into_sections(body: str) -> list[str]:
    sections = _SECTION_SPLIT_RE.split(body)
    return [section.strip() for section in sections if section.strip()]
