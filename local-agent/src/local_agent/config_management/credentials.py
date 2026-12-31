"""OS keyring-backed credential storage with graceful headless fallback.

This module never logs secret values, never returns secret values from status
checks, and never writes plaintext credentials to disk.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

KEYRING_SERVICE_PREFIX = "universal-mcp-agent"

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_ENV_VAR_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_UNUSABLE_BACKEND_MARKERS = ("fail", "null")

logger = logging.getLogger(__name__)


class CredentialStoreError(RuntimeError):
    """Raised when a secret cannot be stored due to validation or backend errors."""


@dataclass(frozen=True, slots=True)
class CredentialStatus:
    """Presence status for a single environment variable (never holds secret value)."""

    name: str
    present: bool
    backend: str
    required: bool


def _validate_server_key(server_key: str) -> str:
    if not isinstance(server_key, str):
        raise TypeError("server_key must be a non-empty string.")
    cleaned = server_key.strip()
    if not cleaned or _CONTROL_CHAR_RE.search(cleaned):
        raise ValueError("server_key must be non-empty and free of control characters.")
    return cleaned


def _validate_env_var_name(env_var_name: str) -> str:
    if not isinstance(env_var_name, str):
        raise TypeError("env_var_name must be a valid environment variable name.")
    cleaned = env_var_name.strip()
    if not _ENV_VAR_NAME_RE.match(cleaned):
        raise ValueError(f"Invalid environment variable name: {cleaned!r}.")
    return cleaned


def _is_usable_backend(backend: Any) -> bool:
    if backend is None:
        return False
    cls = backend.__class__
    module_name = getattr(cls, "__module__", "").lower()
    class_name = getattr(cls, "__name__", "").lower()
    if any(marker in module_name.split(".") for marker in _UNUSABLE_BACKEND_MARKERS):
        return False
    if class_name in {"failkeyring", "nullkeyring"}:
        return False
    priority = getattr(backend, "priority", None)
    return not (isinstance(priority, (int, float)) and priority <= 0)


def _format_backend_name(backend: Any) -> str:
    cls = backend.__class__
    module_name = getattr(cls, "__module__", "")
    class_name = getattr(cls, "__name__", "UnknownKeyring")
    return f"{module_name}.{class_name}" if module_name else class_name


class CredentialStore:
    """Secure OS keyring wrapper scoped under ``KEYRING_SERVICE_PREFIX``."""

    def __init__(self, service_name: str = KEYRING_SERVICE_PREFIX) -> None:
        self.service_name = service_name
        self._keyring: Any | None = None
        self._backend: str = "unavailable"
        self._available: bool = False
        self._probe_keyring()

    def _probe_keyring(self) -> None:
        """Probe whether ``keyring`` is installed and backed by a usable OS store."""
        try:
            import keyring  # type: ignore[import-not-found]
        except ImportError:
            self._keyring = None
            self._backend = "unavailable"
            self._available = False
            logger.debug("OS keyring package is not installed; falling back to env presence.")
            return

        try:
            backend = keyring.get_keyring()
        except Exception as exc:  # noqa: BLE001 - OS keyring backends raise varied errors
            self._keyring = None
            self._backend = "unavailable"
            self._available = False
            logger.warning(
                "OS keyring backend probe failed (%s); credential store unavailable.",
                type(exc).__name__,
            )
            return

        if not _is_usable_backend(backend):
            self._keyring = None
            self._backend = "unavailable"
            self._available = False
            logger.info(
                "OS keyring backend %s is unusable (headless/locked/null); falling back.",
                _format_backend_name(backend),
            )
            return

        self._keyring = keyring
        self._backend = _format_backend_name(backend)
        self._available = True

    @staticmethod
    def _format_key(server_key: str, env_var_name: str) -> str:
        safe_server = _validate_server_key(server_key)
        safe_env = _validate_env_var_name(env_var_name)
        return f"{safe_server}:{safe_env}"

    def is_available(self) -> bool:
        """Return True if a usable OS keyring backend is available."""
        return self._available and self._keyring is not None

    def backend_name(self) -> str:
        """Return the active OS keyring backend identifier or ``'unavailable'``."""
        return self._backend

    def set_secret(self, server_key: str, env_var_name: str, value: str) -> None:
        """Store a non-empty secret value in the OS keyring without logging it."""
        if not isinstance(value, str) or not value or not value.strip():
            raise ValueError("Secret value must be a non-empty string.")
        entry_key = self._format_key(server_key, env_var_name)
        if not self.is_available():
            raise CredentialStoreError(
                "OS keyring is unavailable; cannot securely store credential."
            )
        assert self._keyring is not None
        try:
            self._keyring.set_password(self.service_name, entry_key, value)
        except Exception as exc:
            logger.error(
                "Failed to store credential '%s' for server '%s' (%s).",
                env_var_name,
                server_key,
                type(exc).__name__,
            )
            raise CredentialStoreError(
                f"Failed to store credential '{env_var_name}' in OS keyring."
            ) from exc
        logger.info(
            "Stored credential '%s' for server '%s' using backend %s.",
            env_var_name,
            server_key,
            self._backend,
        )

    def get_secret(self, server_key: str, env_var_name: str) -> str | None:
        """Retrieve a secret value from the OS keyring without logging it."""
        entry_key = self._format_key(server_key, env_var_name)
        if not self.is_available():
            return None
        assert self._keyring is not None
        try:
            return self._keyring.get_password(self.service_name, entry_key)
        except Exception as exc:  # noqa: BLE001 - OS keyring backends raise varied errors
            logger.warning(
                "Failed to read credential '%s' for server '%s' (%s).",
                env_var_name,
                server_key,
                type(exc).__name__,
            )
            return None

    def delete_secret(self, server_key: str, env_var_name: str) -> bool:
        """Delete a stored secret from the OS keyring, returning True if deleted."""
        entry_key = self._format_key(server_key, env_var_name)
        if not self.is_available():
            return False
        assert self._keyring is not None
        try:
            self._keyring.delete_password(self.service_name, entry_key)
        except Exception as exc:  # noqa: BLE001 - OS keyring backends raise varied errors
            if type(exc).__name__ == "PasswordDeleteError":
                return False
            logger.warning(
                "Failed to delete credential '%s' for server '%s' (%s).",
                env_var_name,
                server_key,
                type(exc).__name__,
            )
            return False
        logger.info("Deleted credential '%s' for server '%s'.", env_var_name, server_key)
        return True

    def check_required_env_vars(
        self,
        server_key: str,
        env_vars: Sequence[Mapping[str, Any]],
    ) -> list[CredentialStatus]:
        """Check credential presence in keyring then ``os.environ`` without exposing values."""
        safe_server = _validate_server_key(server_key)
        statuses: list[CredentialStatus] = []
        seen: set[str] = set()

        for item in env_vars:
            if not isinstance(item, Mapping):
                continue
            raw_name = item.get("name", "")
            if not isinstance(raw_name, str):
                continue
            name = raw_name.strip()
            if not name or not _ENV_VAR_NAME_RE.match(name) or name in seen:
                continue
            seen.add(name)
            required = bool(item.get("required", True))

            if self.is_available():
                secret_value = self.get_secret(safe_server, name)
                present_in_keyring = secret_value is not None and secret_value != ""
                del secret_value
                if present_in_keyring:
                    statuses.append(
                        CredentialStatus(
                            name=name,
                            present=True,
                            backend=self._backend,
                            required=required,
                        )
                    )
                    continue

            env_present = bool(os.environ.get(name))
            if env_present:
                statuses.append(
                    CredentialStatus(
                        name=name,
                        present=True,
                        backend="environment",
                        required=required,
                    )
                )
            else:
                statuses.append(
                    CredentialStatus(
                        name=name,
                        present=False,
                        backend=self._backend if self.is_available() else "none",
                        required=required,
                    )
                )

        return statuses


def get_missing_secret_names(statuses: list[CredentialStatus]) -> list[str]:
    """Return the names of required credentials that are not currently present."""
    return [status.name for status in statuses if status.required and not status.present]


__all__ = [
    "KEYRING_SERVICE_PREFIX",
    "CredentialStatus",
    "CredentialStore",
    "CredentialStoreError",
    "get_missing_secret_names",
]
