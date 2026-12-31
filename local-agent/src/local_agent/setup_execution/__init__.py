"""Controlled execution of user-approved MCP setup plans."""

from .base import (
    ApprovedJobPayload,
    CommandResult,
    CommandRunner,
    InstallationAdapter,
    InstallationValidationError,
    InstallResult,
    PrerequisiteCheck,
    default_command_runner,
    ensure_contained_path,
    redact_excerpt,
    reject_shell_metacharacters,
    sanitize_dir_segment,
)
from .docker_adapter import DEFAULT_APPROVED_REGISTRIES, DockerAdapter
from .npm_adapter import NpmAdapter
from .pypi_adapter import PypiAdapter
from .registry import SUPPORTED_METHODS, get_adapter
from .remote_adapter import RemoteAdapter
from .runner import JobExecutor

__all__ = [
    "DEFAULT_APPROVED_REGISTRIES",
    "SUPPORTED_METHODS",
    "ApprovedJobPayload",
    "CommandResult",
    "CommandRunner",
    "DockerAdapter",
    "InstallResult",
    "InstallationAdapter",
    "InstallationValidationError",
    "JobExecutor",
    "NpmAdapter",
    "PrerequisiteCheck",
    "PypiAdapter",
    "RemoteAdapter",
    "default_command_runner",
    "ensure_contained_path",
    "get_adapter",
    "redact_excerpt",
    "reject_shell_metacharacters",
    "sanitize_dir_segment",
]
