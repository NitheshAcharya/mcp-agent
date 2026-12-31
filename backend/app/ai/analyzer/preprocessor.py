"""Input sanitization and validation for user project requirement prompts."""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_PROMPT_LENGTH = 4000

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_EXCESS_NEWLINES_RE = re.compile(r"\n{3,}")


@dataclass(frozen=True, slots=True)
class PreprocessedPrompt:
    """Sanitized representation of a user requirement prompt."""

    original: str
    cleaned: str
    word_count: int
    char_count: int


def preprocess_prompt(prompt: str, *, max_length: int = MAX_PROMPT_LENGTH) -> PreprocessedPrompt:
    """Validate and sanitize a raw natural-language requirement prompt.

    Normalizes line endings, strips non-printable ASCII control characters
    (preserving newlines and tabs), rejects empty inputs, and enforces the
    maximum character length.
    """
    if not isinstance(prompt, str):
        raise TypeError("Prompt must be a string.")

    normalized = prompt.replace("\r\n", "\n").replace("\r", "\n")
    normalized = _CONTROL_CHARS_RE.sub("", normalized)
    normalized = _EXCESS_NEWLINES_RE.sub("\n\n", normalized)
    cleaned = normalized.strip()

    if not cleaned:
        raise ValueError("Prompt cannot be empty.")

    if len(cleaned) > max_length:
        raise ValueError(f"Prompt exceeds maximum length of {max_length} characters.")

    return PreprocessedPrompt(
        original=prompt,
        cleaned=cleaned,
        word_count=len(cleaned.split()),
        char_count=len(cleaned),
    )
