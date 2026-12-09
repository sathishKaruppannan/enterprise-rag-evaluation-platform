"""Phase 1 input validation. Pydantic already enforces length bounds on the
request schema; this catches what schema validation can't (e.g. a
whitespace-only string passes `min_length=1`). PII redaction and
prompt-injection defenses are Phase 8 (spec FR-12) - not attempted here.
"""

from __future__ import annotations

from app.core.exceptions import InvalidRequestError

MAX_QUESTION_LENGTH = 2000


def validate_question(question: str) -> str:
    stripped = question.strip()
    if not stripped:
        raise InvalidRequestError("question must not be empty")
    if len(stripped) > MAX_QUESTION_LENGTH:
        raise InvalidRequestError(f"question must not exceed {MAX_QUESTION_LENGTH} characters")
    return stripped
