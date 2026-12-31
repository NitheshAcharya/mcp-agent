"""Pure, zero-I/O secret, URL, permission, and target validators for setup planning.

All helpers in this module are strictly pure: they perform no filesystem,
network, subprocess, or database operations, and error messages NEVER echo
rejected secret values.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlsplit

MAX_URL_LENGTH = 500

SECRET_KEY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"api[_-]?key", re.IGNORECASE),
    re.compile(r"token", re.IGNORECASE),
    re.compile(r"secret", re.IGNORECASE),
    re.compile(r"pass(?:word|wd)", re.IGNORECASE),
    re.compile(r"credential", re.IGNORECASE),
    re.compile(r"private[_-]?key", re.IGNORECASE),
    re.compile(r"authorization", re.IGNORECASE),
    re.compile(r"cookie", re.IGNORECASE),
    re.compile(r"client[_-]?secret", re.IGNORECASE),
    re.compile(r"connection[_-]?string", re.IGNORECASE),
    re.compile(r"database[_-]?url", re.IGNORECASE),
    re.compile(r"(?:^|[_\-\s.])dsn(?:$|[_\-\s.])", re.IGNORECASE),
    re.compile(r"auth[_-]?header", re.IGNORECASE),
    re.compile(r"bearer", re.IGNORECASE),
)

SECRET_VALUE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:^|[^A-Za-z0-9])sk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"(?:^|[^A-Za-z0-9])gsk_[A-Za-z0-9]{8,}"),
    re.compile(r"(?:^|[^A-Za-z0-9])ghp_[A-Za-z0-9]{8,}"),
    re.compile(r"(?:^|[^A-Za-z0-9])gho_[A-Za-z0-9]{8,}"),
    re.compile(r"(?:^|[^A-Za-z0-9])github_pat_[A-Za-z0-9_]{8,}"),
    re.compile(r"(?:^|[^A-Za-z0-9])xoxb-[A-Za-z0-9-]{8,}"),
    re.compile(r"(?:^|[^A-Za-z0-9])xoxp-[A-Za-z0-9-]{8,}"),
    re.compile(r"(?:^|[^A-Za-z0-9])AKIA[0-9A-Z]{16}(?:$|[^A-Za-z0-9])"),
    re.compile(r"(?:^|[^A-Za-z0-9])eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]+)?"),
    re.compile(r"postgres(?:ql)?://[^:@\s]+:[^@\s]+@", re.IGNORECASE),
)

SHELL_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r";"),
    re.compile(r"&&"),
    re.compile(r"\|\|"),
    re.compile(r"\|"),
    re.compile(r"`"),
    re.compile(r"\$\("),
    re.compile(r"[\r\n]"),
)

_HIGH_RISK_PERMISSION_PATTERN = re.compile(
    r"(?:^|[^a-z0-9])"
    r"(?:filesystem_write|sql_write|write|delete|execute|shell|admin|root|push)"
    r"(?:$|[^a-z0-9])",
    re.IGNORECASE,
)

_ENV_PLACEHOLDER_RE = re.compile(r"^<[A-Z][A-Z0-9_]*>$")
_SAFE_ENV_VAR_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

_INSTALLATION_TARGET_KEY_PATTERN = re.compile(
    r"(?:^|[_\-\s.])"
    r"(?:package|package_name|package_or_image|image|docker_image|"
    r"installation_target|install_target|target|command|executable|binary)"
    r"(?:$|[_\-\s.])",
    re.IGNORECASE,
)


class SecretValueRejectedError(ValueError):
    """Raised when a secret key, secret-like value, or unsafe target is rejected.

    The exception message names only the offending key path and reason and never
    includes the rejected value.
    """

    def __init__(self, message: str, *, key: str | None = None) -> None:
        super().__init__(message)
        self.key = key


def _is_secret_key(key: str, known_secret_env_vars_folded: frozenset[str]) -> bool:
    """Return True if a configuration key resembles a secret or known env var."""
    normalized = key.strip()
    if not normalized:
        return False
    if normalized.casefold() in known_secret_env_vars_folded:
        return True
    return any(pattern.search(normalized) for pattern in SECRET_KEY_PATTERNS)


def _contains_secret_value(value: str) -> bool:
    """Return True if a string contains a known credential or token signature."""
    return any(pattern.search(value) for pattern in SECRET_VALUE_PATTERNS)


def _contains_shell_injection(value: str) -> bool:
    """Return True if a string contains shell control or newline sequences."""
    return any(pattern.search(value) for pattern in SHELL_INJECTION_PATTERNS)


def validate_installation_target(target: Any, field_name: str = "installation_target") -> str:
    """Validate that an installation target is a clean string without shell metacharacters."""
    if not isinstance(target, str):
        raise SecretValueRejectedError(
            f"Installation target '{field_name}' must be a string.",
            key=field_name,
        )
    if _contains_shell_injection(target):
        raise SecretValueRejectedError(
            f"Installation target '{field_name}' contains disallowed shell control characters.",
            key=field_name,
        )
    cleaned = target.strip()
    if not cleaned:
        raise SecretValueRejectedError(
            f"Installation target '{field_name}' must not be empty.",
            key=field_name,
        )
    if _contains_secret_value(cleaned):
        raise SecretValueRejectedError(
            f"Installation target '{field_name}' appears to contain a secret value.",
            key=field_name,
        )
    return cleaned


def _validate_value(
    value: Any,
    *,
    key_path: str,
    leaf_key: str,
    known_secret_env_vars_folded: frozenset[str],
    is_install_target: bool,
) -> Any:
    """Recursively validate a config value without ever echoing rejected contents."""
    if isinstance(value, Mapping):
        sanitized: dict[str, Any] = {}
        for raw_k, raw_v in value.items():
            if not isinstance(raw_k, str):
                raise SecretValueRejectedError(
                    f"Configuration key under '{key_path}' must be a string.",
                    key=key_path,
                )
            child_path = f"{key_path}.{raw_k}" if key_path else raw_k
            if _is_secret_key(raw_k, known_secret_env_vars_folded):
                raise SecretValueRejectedError(
                    f"Configuration key '{child_path}' is rejected because it looks like a secret. "
                    "Use environment variable placeholders instead.",
                    key=child_path,
                )
            child_is_target = is_install_target or bool(
                _INSTALLATION_TARGET_KEY_PATTERN.search(raw_k)
            )
            sanitized[raw_k] = _validate_value(
                raw_v,
                key_path=child_path,
                leaf_key=raw_k,
                known_secret_env_vars_folded=known_secret_env_vars_folded,
                is_install_target=child_is_target,
            )
        return sanitized

    if isinstance(value, list):
        return [
            _validate_value(
                item,
                key_path=f"{key_path}[{idx}]",
                leaf_key=leaf_key,
                known_secret_env_vars_folded=known_secret_env_vars_folded,
                is_install_target=is_install_target,
            )
            for idx, item in enumerate(value)
        ]

    if isinstance(value, tuple):
        return [
            _validate_value(
                item,
                key_path=f"{key_path}[{idx}]",
                leaf_key=leaf_key,
                known_secret_env_vars_folded=known_secret_env_vars_folded,
                is_install_target=is_install_target,
            )
            for idx, item in enumerate(value)
        ]

    if isinstance(value, str):
        if _contains_secret_value(value):
            raise SecretValueRejectedError(
                f"Configuration field '{key_path}' is rejected because its value matches a "
                "secret credential pattern.",
                key=key_path,
            )
        if is_install_target and _contains_shell_injection(value):
            raise SecretValueRejectedError(
                f"Installation target '{key_path}' contains disallowed shell control characters.",
                key=key_path,
            )
        return value

    if isinstance(value, (bytes, bytearray)):
        raise SecretValueRejectedError(
            f"Configuration field '{key_path}' must not contain raw binary data.",
            key=key_path,
        )

    return value


def validate_non_secret_config(
    config: Mapping[str, Any],
    known_secret_env_vars: Sequence[str] = (),
) -> dict[str, Any]:
    """Validate that a user-supplied config mapping contains no secrets or unsafe targets.

    Args:
        config: Mapping of non-secret configuration keys to JSON-like values.
        known_secret_env_vars: Environment variable names known to hold secrets
            for the target MCP server; matched case-insensitively.

    Returns:
        A deep-copied dictionary containing the validated configuration.

    Raises:
        SecretValueRejectedError: If any key resembles a secret, matches a known
            secret environment variable, contains a secret-like string value, or
            contains shell-injection characters inside an installation target.
    """
    if not isinstance(config, Mapping):
        raise TypeError("config must be a mapping.")

    known_folded = frozenset(
        name.strip().casefold()
        for name in known_secret_env_vars
        if isinstance(name, str) and name.strip()
    )
    return _validate_value(
        config,
        key_path="",
        leaf_key="",
        known_secret_env_vars_folded=known_folded,
        is_install_target=False,
    )


def _extract_permission_text(permission: Mapping[str, Any]) -> str:
    """Collect permission text fields inspected for dangerous scopes."""
    parts: list[str] = []
    for field_name in ("scope", "permission", "name", "access", "level", "action", "description"):
        val = permission.get(field_name)
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())
    return " ".join(parts)


def assess_permission_risks(
    permissions: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Flag dangerous permission scopes as high-risk requiring explicit review.

    Returns a new list of dictionaries with ``risk_level`` and
    ``requires_explicit_review`` guaranteed to be populated safely.
    """
    assessed: list[dict[str, Any]] = []
    for perm in permissions:
        if not isinstance(perm, Mapping):
            continue
        item = dict(perm)
        text = _extract_permission_text(item)
        existing_risk = str(item.get("risk_level") or "low").strip().lower()
        if existing_risk not in {"low", "medium", "high"}:
            existing_risk = "medium"

        if _HIGH_RISK_PERMISSION_PATTERN.search(text):
            item["risk_level"] = "high"
            item["requires_explicit_review"] = True
        else:
            item["risk_level"] = existing_risk
            item["requires_explicit_review"] = bool(
                item.get("requires_explicit_review", False) or existing_risk == "high"
            )
        assessed.append(item)
    return assessed


def sanitize_url(url: Any) -> str:
    """Validate and return an HTTP/HTTPS URL with strict safety checks.

    Allows only ``http`` or ``https`` schemes with a non-empty hostname, no
    whitespace or control characters, no embedded user credentials, and length
    at most ``MAX_URL_LENGTH`` (500) characters.
    """
    if not isinstance(url, str):
        raise TypeError("URL must be a string.")
    if not url:
        raise ValueError("URL must not be empty.")
    if len(url) > MAX_URL_LENGTH:
        raise ValueError(f"URL exceeds maximum allowed length of {MAX_URL_LENGTH} characters.")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise ValueError("URL must not contain whitespace or control characters.")

    parsed = urlsplit(url)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise ValueError("URL scheme must be 'http' or 'https'.")
    if not parsed.hostname:
        raise ValueError("URL must include a non-empty hostname.")
    if parsed.username is not None or parsed.password is not None:
        raise SecretValueRejectedError("URL must not include embedded credentials.", key="url")

    return url


def _normalize_env_placeholder_map(env_mapping: Mapping[str, Any]) -> dict[str, str]:
    """Ensure every environment variable entry uses an ``<ENV_VAR_NAME>`` placeholder."""
    sanitized: dict[str, str] = {}
    for raw_key, raw_value in env_mapping.items():
        if not isinstance(raw_key, str) or not _SAFE_ENV_VAR_NAME_RE.fullmatch(raw_key.strip()):
            raise SecretValueRejectedError(
                "Environment variable name in proposed configuration is invalid.",
                key="env",
            )
        env_name = raw_key.strip()
        expected_placeholder = f"<{env_name.upper()}>"
        if isinstance(raw_value, str) and _ENV_PLACEHOLDER_RE.fullmatch(raw_value.strip()):
            # Confirm placeholder does not sneak a real secret shape and keep uppercase token.
            placeholder = raw_value.strip()
            sanitized[env_name] = (
                placeholder if placeholder == expected_placeholder else expected_placeholder
            )
        else:
            sanitized[env_name] = expected_placeholder
    return sanitized


def sanitize_proposed_config(config: dict[str, Any]) -> dict[str, Any]:
    """Return a sanitized copy of ``proposed_config`` free of secret values.

    - Environment variable entries under ``env`` and ``env_placeholders`` are
      restricted strictly to ``<ENV_VAR_NAME>`` placeholders.
    - ``non_secret_config`` is validated recursively via
      :func:`validate_non_secret_config`.
    - ``endpoint_url`` (when present) is validated via :func:`sanitize_url`.
    - ``package_or_image`` (when present) is validated via
      :func:`validate_installation_target`.
    """
    if not isinstance(config, Mapping):
        raise TypeError("proposed_config must be a mapping.")

    known_env_vars: list[str] = []
    for env_section in ("env", "env_placeholders"):
        section = config.get(env_section)
        if isinstance(section, Mapping):
            known_env_vars.extend(str(k) for k in section)

    sanitized: dict[str, Any] = {}
    for key, value in config.items():
        if key in {"env", "env_placeholders"}:
            if not isinstance(value, Mapping):
                raise ValueError(f"proposed_config['{key}'] must be a mapping.")
            sanitized[key] = _normalize_env_placeholder_map(value)
        elif key == "non_secret_config":
            if not isinstance(value, Mapping):
                raise ValueError("proposed_config['non_secret_config'] must be a mapping.")
            sanitized[key] = validate_non_secret_config(
                value, known_secret_env_vars=known_env_vars
            )
        elif key == "endpoint_url" and value is not None:
            sanitized[key] = sanitize_url(value)
        elif key == "package_or_image" and value is not None:
            sanitized[key] = validate_installation_target(value, field_name="package_or_image")
        elif isinstance(value, str) and _contains_secret_value(value):
            raise SecretValueRejectedError(
                f"proposed_config['{key}'] is rejected because its value matches a secret pattern.",
                key=key,
            )
        else:
            sanitized[key] = value
    return sanitized


__all__ = [
    "MAX_URL_LENGTH",
    "SECRET_KEY_PATTERNS",
    "SECRET_VALUE_PATTERNS",
    "SHELL_INJECTION_PATTERNS",
    "SecretValueRejectedError",
    "assess_permission_risks",
    "sanitize_proposed_config",
    "sanitize_url",
    "validate_installation_target",
    "validate_non_secret_config",
]
