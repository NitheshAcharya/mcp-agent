"""Controlled Docker image pull adapter with registry allowlist enforcement."""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from pathlib import Path

from .base import (
    CommandRunner,
    InstallationAdapter,
    InstallationValidationError,
    InstallResult,
    PrerequisiteCheck,
    default_command_runner,
    redact_excerpt,
    reject_shell_metacharacters,
)

DOCKER_IMAGE_RE = re.compile(
    r"^([a-z0-9.-]+(:[0-9]+)?/)?[a-z0-9._-]+(/[a-z0-9._-]+)*"
    r"(:[a-zA-Z0-9._-]+)?(@sha256:[a-f0-9]{64})?$"
)
_MAX_IMAGE_LENGTH = 255

DEFAULT_APPROVED_REGISTRIES: frozenset[str] = frozenset(
    {
        "ghcr.io",
        "docker.io",
        "index.docker.io",
        "registry.hub.docker.com",
        "mcr.microsoft.com",
        "gcr.io",
    }
)
_DOCKER_HUB_ALIASES: frozenset[str] = frozenset(
    {"docker.io", "index.docker.io", "registry.hub.docker.com"}
)


def _extract_registry_host(image: str) -> str | None:
    """Return explicit registry host if present, or None for implicit Docker Hub refs."""
    name_part = image.split("@", 1)[0]
    if "/" not in name_part:
        return None
    first_segment = name_part.split("/", 1)[0]
    if "." in first_segment or ":" in first_segment or first_segment == "localhost":
        return first_segment.split(":", 1)[0].lower()
    return None


def _extract_version_hint(image: str) -> str | None:
    if "@sha256:" in image:
        return f"sha256:{image.split('@sha256:', 1)[1][:12]}"
    last_segment = image.rsplit("/", 1)[-1]
    if ":" in last_segment:
        return last_segment.split(":", 1)[1]
    return None


class DockerAdapter(InstallationAdapter):
    """Pulls approved container images without starting containers or granting privileges."""

    method = "docker"

    def __init__(
        self,
        *,
        approved_registries: set[str] | frozenset[str] | None = None,
        command_runner: CommandRunner | None = None,
        which_fn: Callable[[str], str | None] | None = None,
        redactor: Callable[[str], str] | None = None,
    ) -> None:
        self.approved_registries: frozenset[str] = (
            frozenset(host.strip().lower() for host in approved_registries)
            if approved_registries is not None
            else DEFAULT_APPROVED_REGISTRIES
        )
        self._run: CommandRunner = command_runner or default_command_runner
        self._which: Callable[[str], str | None] = which_fn or shutil.which
        self._redactor = redactor

    def validate_target(self, target: str) -> str:
        reject_shell_metacharacters(target, field_name="Docker image reference")
        candidate = target.strip()
        if not candidate:
            raise InstallationValidationError("Docker image reference must not be empty.")
        if len(candidate) > _MAX_IMAGE_LENGTH:
            raise InstallationValidationError(
                f"Docker image reference exceeds max length ({_MAX_IMAGE_LENGTH})."
            )
        if candidate.startswith("-"):
            raise InstallationValidationError("Docker image reference must not start with '-'.")
        if ".." in candidate:
            raise InstallationValidationError("Docker image reference must not contain '..'.")
        if any(ch.isspace() for ch in candidate):
            raise InstallationValidationError("Docker image reference must not contain whitespace.")
        if not DOCKER_IMAGE_RE.fullmatch(candidate):
            raise InstallationValidationError(
                f"Invalid Docker image reference: {candidate!r}."
            )

        registry_host = _extract_registry_host(candidate)
        if registry_host is None:
            if not (self.approved_registries & _DOCKER_HUB_ALIASES):
                raise InstallationValidationError(
                    "Implicit Docker Hub image references are not allowed by approved_registries."
                )
        elif registry_host not in self.approved_registries:
            raise InstallationValidationError(
                f"Docker registry '{registry_host}' is not in the approved registry allowlist."
            )

        return candidate

    def check_prerequisites(self) -> PrerequisiteCheck:
        docker_bin = self._which("docker")
        if not docker_bin:
            return PrerequisiteCheck(
                ok=False,
                runtime="docker",
                manager="docker",
                version=None,
                message="Docker CLI ('docker') was not found on PATH.",
            )
        ver_res = self._run([docker_bin, "--version"], timeout=10.0)
        version = ver_res.stdout.strip() if ver_res.returncode == 0 else None
        return PrerequisiteCheck(
            ok=True,
            runtime="docker",
            manager="docker",
            version=version,
            message=f"Docker CLI detected ({version or 'version unavailable'}).",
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
                message="Installation cancelled before docker pull started.",
                error="cancelled",
            )

        docker_bin = self._which("docker") or "docker"
        result = self._run([docker_bin, "pull", validated], timeout=timeout)
        stdout_excerpt = redact_excerpt(result.stdout, redactor=self._redactor)
        stderr_excerpt = redact_excerpt(result.stderr, redactor=self._redactor)
        if result.returncode != 0:
            return InstallResult(
                success=False,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=None,
                message=f"docker pull failed for '{validated}' (exit code {result.returncode}).",
                error=stderr_excerpt or stdout_excerpt or f"exit code {result.returncode}",
                stdout_excerpt=stdout_excerpt,
                stderr_excerpt=stderr_excerpt,
            )

        return InstallResult(
            success=True,
            installation_method=self.method,
            target=validated,
            installed_version=_extract_version_hint(validated),
            install_path=None,
            message=f"Pulled Docker image '{validated}' without starting any container.",
            stdout_excerpt=stdout_excerpt,
            stderr_excerpt=stderr_excerpt,
        )

    def verify(
        self,
        target: str,
        *,
        install_dir: Path,
        timeout: float = 30.0,
    ) -> tuple[bool, str]:
        del install_dir
        validated = self.validate_target(target)
        docker_bin = self._which("docker") or "docker"
        res = self._run(
            [docker_bin, "image", "inspect", "--format", "{{.Id}}", validated],
            timeout=timeout,
        )
        if res.returncode != 0 or not res.stdout.strip():
            stderr_excerpt = redact_excerpt(res.stderr, redactor=self._redactor, max_chars=400)
            return (
                False,
                f"Docker image '{validated}' could not be inspected: {stderr_excerpt or 'missing'}",
            )
        image_id = res.stdout.strip().splitlines()[0].strip()
        return True, f"Verified Docker image '{validated}' ({image_id[:19]})."

    def rollback(self, target: str, *, install_dir: Path) -> str:
        del install_dir
        validated = self.validate_target(target)
        return (
            f"Skipped deleting Docker image '{validated}' to avoid removing a shared image "
            "that may be used by other projects."
        )
