"""Adapter registry for controlled MCP server installation methods."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .base import CommandRunner, InstallationAdapter, InstallationValidationError
from .docker_adapter import DockerAdapter
from .npm_adapter import NpmAdapter
from .pypi_adapter import PypiAdapter
from .remote_adapter import RemoteAdapter

SUPPORTED_METHODS: tuple[str, ...] = ("npm", "pypi", "docker", "remote")


def get_adapter(
    method: str,
    *,
    allow_npm: bool = True,
    allow_pypi: bool = True,
    allow_docker: bool = True,
    allowed_npm_scopes: set[str] | None = None,
    allowed_docker_registries: set[str] | frozenset[str] | None = None,
    command_runner: CommandRunner | None = None,
    which_fn: Callable[[str], str | None] | None = None,
    client_factory: Callable[[float], Any] | None = None,
    redactor: Callable[[str], str] | None = None,
) -> InstallationAdapter:
    """Resolve an installation adapter for a verified installation method."""
    normalized = (method or "").strip().lower()
    if normalized == "unknown":
        raise InstallationValidationError(
            "Installation method 'unknown' cannot be executed. Update the setup plan with "
            "a verified method: npm, pypi, docker, or remote."
        )
    if normalized == "npm":
        if not allow_npm:
            raise InstallationValidationError(
                "Installation method 'npm' is disabled by local agent policy."
            )
        return NpmAdapter(
            allowed_scopes=allowed_npm_scopes,
            command_runner=command_runner,
            which_fn=which_fn,
            redactor=redactor,
        )
    if normalized == "pypi":
        if not allow_pypi:
            raise InstallationValidationError(
                "Installation method 'pypi' is disabled by local agent policy."
            )
        return PypiAdapter(
            command_runner=command_runner,
            which_fn=which_fn,
            redactor=redactor,
        )
    if normalized == "docker":
        if not allow_docker:
            raise InstallationValidationError(
                "Installation method 'docker' is disabled by local agent policy."
            )
        return DockerAdapter(
            approved_registries=allowed_docker_registries,
            command_runner=command_runner,
            which_fn=which_fn,
            redactor=redactor,
        )
    if normalized == "remote":
        return RemoteAdapter(
            client_factory=client_factory,
            redactor=redactor,
        )

    supported = ", ".join(SUPPORTED_METHODS)
    raise InstallationValidationError(
        f"Unsupported installation method {method!r}. Supported methods are: {supported}."
    )
