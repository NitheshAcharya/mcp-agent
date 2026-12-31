"""Utilities for redacting secrets from logs, errors, and outbound payloads."""

import re
from collections.abc import Mapping, Sequence
from typing import Any

REDACTED = "[REDACTED]"

_SECRET_VALUE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Credentialed URLs across any scheme (postgres://, mysql://, redis://, mongodb+srv://, amqp://, https://, etc.)
    (
        re.compile(r"(?i)([a-z][a-z0-9+.-]*://)[^\s:@/\"']*:[^\s@/\"']+(@)"),
        rf"\1{REDACTED}:{REDACTED}\2",
    ),
    # Authorization Bearer tokens
    (
        re.compile(r"(?i)\b(Bearer\s+)(?!\[REDACTED\])[^\s\"',;}\]]+"),
        rf"\1{REDACTED}",
    ),
    # Env-style and key/value secret assignments: *_API_KEY=..., *_TOKEN=..., *_SECRET=..., *_PASSWORD=..., *_PASSWD=..., *_CREDENTIAL=...
    (
        re.compile(
            r"(?i)\b(?!max_tokens\b|prompt_tokens\b|completion_tokens\b|total_tokens\b)"
            r"(?![A-Z0-9_]*(?:_count|_length|_configured|_enabled|_present|_status|_limit)\b)"
            r"([A-Z0-9_]*(?:API_KEY|APIKEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL)[A-Z0-9_]*[\"']?\s*[:=]\s*)"
            r"(?!\[REDACTED\])(?:\"[^\"]*\"|'[^']*'|[^\s,;}\]]+)"
        ),
        rf"\1{REDACTED}",
    ),
    # Well-known API token and key formats
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"), REDACTED),
    (re.compile(r"\bgsk_[A-Za-z0-9_-]{8,}\b"), REDACTED),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}"), REDACTED),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{8,}\b"), REDACTED),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{8,}\b"), REDACTED),
    (re.compile(r"\bxox[bpaors]-[A-Za-z0-9-]{8,}\b"), REDACTED),
    (re.compile(r"\bAKIA[0-9A-Z]{12,}\b"), REDACTED),
    # JWTs
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
        REDACTED,
    ),
)

_SECRET_KEY_MARKERS: tuple[str, ...] = (
    "api_key",
    "apikey",
    "token",
    "secret",
    "password",
    "passwd",
    "pwd",
    "authorization",
    "cookie",
    "credential",
    "private_key",
    "dsn",
    "database_url",
    "connection_string",
    "auth_header",
    "bearer",
)

_NON_SECRET_KEY_EXACT: frozenset[str] = frozenset(
    {
        "max_tokens",
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
    }
)

_NON_SECRET_KEY_SUFFIXES: tuple[str, ...] = (
    "_count",
    "_length",
    "_configured",
    "_enabled",
    "_present",
    "_status",
    "_limit",
)


def _is_secret_key(key: Any) -> bool:
    normalized = str(key).strip().lower().replace("-", "_")
    if not normalized or normalized in _NON_SECRET_KEY_EXACT:
        return False
    if normalized.endswith(_NON_SECRET_KEY_SUFFIXES):
        return False
    return any(marker in normalized for marker in _SECRET_KEY_MARKERS)


def redact_secrets(text: str, extra_secrets: Sequence[str] = ()) -> str:
    """Redact known secret patterns and explicit secret strings from text."""
    if not text:
        return text

    redacted = text
    # Replace explicit secrets longest-first to avoid partial leftover substrings.
    unique_extras = sorted(
        {secret for secret in extra_secrets if isinstance(secret, str) and secret},
        key=len,
        reverse=True,
    )
    for secret in unique_extras:
        if secret in redacted:
            redacted = redacted.replace(secret, REDACTED)

    for pattern, replacement in _SECRET_VALUE_PATTERNS:
        redacted = pattern.sub(replacement, redacted)

    return redacted


def redact_payload(obj: Any, extra_secrets: Sequence[str] = ()) -> Any:
    """Recursively redact secret keys and secret-bearing string values in nested structures."""
    if isinstance(obj, str):
        return redact_secrets(obj, extra_secrets=extra_secrets)

    if isinstance(obj, Mapping):
        sanitized: dict[Any, Any] = {}
        for key, value in obj.items():
            if _is_secret_key(key):
                if value is None or isinstance(value, bool) or (isinstance(value, str) and not value):
                    sanitized[key] = value
                else:
                    sanitized[key] = REDACTED
            else:
                sanitized[key] = redact_payload(value, extra_secrets=extra_secrets)
        return sanitized

    if isinstance(obj, list):
        return [redact_payload(item, extra_secrets=extra_secrets) for item in obj]

    if isinstance(obj, tuple):
        return tuple(redact_payload(item, extra_secrets=extra_secrets) for item in obj)

    if isinstance(obj, set):
        return {redact_payload(item, extra_secrets=extra_secrets) for item in obj}

    return obj
