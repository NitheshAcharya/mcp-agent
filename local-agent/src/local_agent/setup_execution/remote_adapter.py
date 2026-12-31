"""Remote HTTP/HTTPS MCP endpoint reachability adapter (no local installation)."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .base import (
    InstallationAdapter,
    InstallationValidationError,
    InstallResult,
    PrerequisiteCheck,
    redact_excerpt,
    reject_shell_metacharacters,
)

try:
    import httpx
except ImportError:  # pragma: no cover - optional runtime dependency fallback
    httpx = None  # type: ignore[assignment]

_MAX_URL_LENGTH = 500
_HOSTNAME_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_BLOCKED_METADATA_HOSTS: frozenset[str] = frozenset(
    {
        "169.254.169.254",
        "fd00:ec2::254",
        "metadata.google.internal",
        "metadata.goog",
        "localhost",
    }
)
_BLOCKED_HOST_SUFFIXES: tuple[str, ...] = (".local", ".internal", ".localhost")


def _validate_public_hostname(hostname: str) -> None:
    lower = hostname.strip().lower().rstrip(".")
    if not lower:
        raise InstallationValidationError("Remote endpoint URL must include a hostname.")
    if lower in _BLOCKED_METADATA_HOSTS:
        raise InstallationValidationError(
            f"Remote endpoint hostname '{hostname}' is blocked for safety."
        )
    if any(lower.endswith(suffix) for suffix in _BLOCKED_HOST_SUFFIXES):
        raise InstallationValidationError(
            f"Remote endpoint hostname '{hostname}' must be a public hostname."
        )

    # Check IP literals (IPv4 or IPv6)
    try:
        ip = ipaddress.ip_address(lower)
    except ValueError:
        ip = None

    if ip is not None:
        if not ip.is_global:
            raise InstallationValidationError(
                f"Remote endpoint IP '{hostname}' must be a publicly routable address."
            )
        return

    # Domain hostname validation
    if "." not in lower or ".." in lower:
        raise InstallationValidationError(
            f"Remote endpoint hostname '{hostname}' must be a valid public domain name."
        )
    labels = lower.split(".")
    if any(not _HOSTNAME_LABEL_RE.fullmatch(label) for label in labels):
        raise InstallationValidationError(
            f"Remote endpoint hostname '{hostname}' contains invalid characters."
        )


def _default_client_factory(timeout: float) -> Any:
    if httpx is None:
        raise RuntimeError("httpx is required for remote endpoint reachability checks.")
    return httpx.Client(timeout=timeout, follow_redirects=False)


class RemoteAdapter(InstallationAdapter):
    """Validates remote MCP HTTP/HTTPS endpoints and checks read-only reachability."""

    method = "remote"

    def __init__(
        self,
        *,
        client_factory: Callable[[float], Any] | None = None,
        redactor: Callable[[str], str] | None = None,
    ) -> None:
        self._client_factory = client_factory or _default_client_factory
        self._redactor = redactor

    def validate_target(self, target: str) -> str:
        reject_shell_metacharacters(target, field_name="remote endpoint URL")
        candidate = target.strip()
        if not candidate:
            raise InstallationValidationError("Remote endpoint URL must not be empty.")
        if len(candidate) > _MAX_URL_LENGTH:
            raise InstallationValidationError(
                f"Remote endpoint URL exceeds max length ({_MAX_URL_LENGTH})."
            )
        if any(ch.isspace() for ch in candidate):
            raise InstallationValidationError("Remote endpoint URL must not contain whitespace.")

        try:
            parsed = urlsplit(candidate)
        except ValueError as exc:
            raise InstallationValidationError(f"Invalid remote endpoint URL: {exc}") from exc

        scheme = parsed.scheme.lower()
        if scheme not in {"http", "https"}:
            raise InstallationValidationError(
                f"Remote endpoint URL must use http:// or https:// (got '{scheme or 'none'}')."
            )
        if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
            raise InstallationValidationError(
                "Remote endpoint URL must not contain embedded credentials."
            )
        if not parsed.hostname:
            raise InstallationValidationError("Remote endpoint URL must include a hostname.")
        _validate_public_hostname(parsed.hostname)
        return candidate

    def check_prerequisites(self) -> PrerequisiteCheck:
        return PrerequisiteCheck(
            ok=True,
            runtime="network",
            manager="http",
            version=None,
            message="Remote HTTP/HTTPS MCP endpoint requires network access only.",
        )

    def install(
        self,
        target: str,
        *,
        install_dir: Path,
        timeout: float = 120.0,
        cancel_check: Callable[[], bool] | None = None,
    ) -> InstallResult:
        del install_dir
        validated = self.validate_target(target)
        if cancel_check is not None and cancel_check():
            return InstallResult(
                success=False,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=None,
                message="Reachability check cancelled before request started.",
                error="cancelled",
            )

        scheme_note = (
            " Note: https:// is strongly preferred over http://."
            if validated.lower().startswith("http://")
            else ""
        )
        check_timeout = min(timeout, 20.0)

        _handled_errors: tuple[type[BaseException], ...] = (
            (OSError, RuntimeError, ValueError, httpx.HTTPError)
            if httpx is not None
            else (OSError, RuntimeError, ValueError)
        )
        try:
            client = self._client_factory(check_timeout)
            with client:
                response = client.head(validated)
        except _handled_errors as exc:
            error_text = redact_excerpt(str(exc), redactor=self._redactor, max_chars=400)
            return InstallResult(
                success=False,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=None,
                message=f"Remote endpoint '{validated}' could not be reached.{scheme_note}",
                error=error_text or type(exc).__name__,
            )

        status = int(response.status_code)
        headers = getattr(response, "headers", {}) or {}
        www_auth = str(headers.get("www-authenticate", "") or headers.get("WWW-Authenticate", ""))
        auth_indicated = status in {401, 403} or bool(www_auth.strip())

        if status in {401, 403}:
            return InstallResult(
                success=True,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=None,
                message=(
                    f"Remote endpoint '{validated}' is reachable (HTTP {status}) and requires "
                    f"authentication or OAuth authorization.{scheme_note}"
                ),
                requires_user_action=True,
            )

        if 200 <= status < 300 or status in {405, 406}:
            return InstallResult(
                success=True,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=None,
                message=(
                    f"Remote endpoint '{validated}' is reachable (HTTP {status}); "
                    f"no local installation required.{scheme_note}"
                ),
                requires_user_action=auth_indicated,
            )

        if 300 <= status < 400:
            return InstallResult(
                success=False,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=None,
                message=(
                    f"Remote endpoint '{validated}' returned redirect HTTP {status}. "
                    "Redirects are not followed automatically; please verify the final URL."
                    f"{scheme_note}"
                ),
                error=f"HTTP {status} redirect not followed",
                requires_user_action=True,
            )

        return InstallResult(
            success=False,
            installation_method=self.method,
            target=validated,
            installed_version=None,
            install_path=None,
            message=f"Remote endpoint '{validated}' returned HTTP {status}.{scheme_note}",
            error=f"HTTP {status}",
        )

    def verify(
        self,
        target: str,
        *,
        install_dir: Path,
        timeout: float = 30.0,
    ) -> tuple[bool, str]:
        del install_dir, timeout
        validated = self.validate_target(target)
        return (
            True,
            f"Remote endpoint '{validated}' requires no local files to verify.",
        )

    def rollback(self, target: str, *, install_dir: Path) -> str:
        del install_dir
        validated = self.validate_target(target)
        return f"No local rollback required for remote endpoint '{validated}'."
