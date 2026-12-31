"""Base contracts, validation models, and safe command execution primitives."""

from __future__ import annotations

import re
import subprocess
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SHELL_METACHAR_TOKENS: tuple[str, ...] = (
    ";",
    "&&",
    "||",
    "|",
    "`",
    "$(",
    "\n",
    "\r",
    "<",
    ">",
    "\x00",
)

_SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9._-]+")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")


class InstallationValidationError(ValueError):
    """Raised when an installation payload, method, target, or path fails validation."""


def reject_shell_metacharacters(value: str, *, field_name: str = "value") -> str:
    """Reject shell operators, redirections, line breaks, and null bytes."""
    if not isinstance(value, str):
        raise InstallationValidationError(f"{field_name} must be a string.")
    for token in SHELL_METACHAR_TOKENS:
        if token in value:
            label = repr(token) if token in {"\n", "\r", "\x00"} else f"'{token}'"
            raise InstallationValidationError(
                f"{field_name} contains forbidden shell metacharacter {label}."
            )
    if _CONTROL_CHAR_RE.search(value):
        raise InstallationValidationError(f"{field_name} contains forbidden control characters.")
    return value


def ensure_contained_path(base_dir: Path, target_dir: Path) -> Path:
    """Resolve both paths and ensure target_dir is strictly inside base_dir."""
    base_resolved = base_dir.resolve()
    target_resolved = target_dir.resolve()
    if target_resolved == base_resolved:
        raise InstallationValidationError(
            f"Target directory '{target_resolved}' must be a subdirectory of '{base_resolved}'."
        )
    if not target_resolved.is_relative_to(base_resolved):
        raise InstallationValidationError(
            f"Target directory '{target_resolved}' escapes base directory '{base_resolved}'."
        )
    return target_resolved


def sanitize_dir_segment(name: str, *, fallback: str = "server") -> str:
    """Build a safe single directory name containing only [A-Za-z0-9._-]."""
    cleaned = _SAFE_SEGMENT_RE.sub("_", name.strip()).strip("._-")
    cleaned = cleaned.replace("..", "_")
    if not cleaned:
        return fallback
    return cleaned[:96]


def redact_excerpt(
    text: str,
    *,
    redactor: Callable[[str], str] | None = None,
    max_chars: int = 1000,
) -> str:
    """Apply optional redactor before truncating output excerpts."""
    if not text:
        return ""
    sanitized = redactor(text) if redactor is not None else text
    if len(sanitized) <= max_chars:
        return sanitized
    return f"{sanitized[:max_chars]}... [truncated]"


@dataclass(slots=True)
class CommandResult:
    """Captured result from executing a subprocess without a shell."""

    returncode: int
    stdout: str
    stderr: str


class CommandRunner(Protocol):
    """Protocol for safe argument-array subprocess execution."""

    def __call__(
        self,
        args: list[str],
        *,
        cwd: Path | None = None,
        timeout: float = 120.0,
    ) -> CommandResult: ...


def default_command_runner(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    timeout: float = 120.0,
) -> CommandResult:
    """Execute a command using an explicit argument array with shell=False."""
    if isinstance(args, (str, bytes)) or not isinstance(args, Sequence) or len(args) == 0:
        raise InstallationValidationError("Command args must be a non-empty list of strings.")
    cmd: list[str] = []
    for item in args:
        if not isinstance(item, str) or "\x00" in item:
            raise InstallationValidationError(
                "Each command argument must be a string without null bytes."
            )
        cmd.append(item)
    if timeout <= 0:
        raise InstallationValidationError("Command timeout must be positive.")

    try:
        completed = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd is not None else None,
            shell=False,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return CommandResult(
            returncode=completed.returncode,
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout if isinstance(exc.stdout, str) else ""
        stderr = exc.stderr if isinstance(exc.stderr, str) else ""
        msg = f"Command timed out after {timeout:.1f}s."
        return CommandResult(
            returncode=124,
            stdout=stdout,
            stderr=f"{stderr}\n{msg}".strip(),
        )
    except FileNotFoundError:
        return CommandResult(
            returncode=127,
            stdout="",
            stderr=f"Executable not found: {cmd[0]}",
        )
    except OSError as exc:
        return CommandResult(
            returncode=126,
            stdout="",
            stderr=f"Failed to execute command '{cmd[0]}': {exc}",
        )


class ApprovedJobPayload(BaseModel):
    """Strict validated payload proving a setup plan job was explicitly approved."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    job_id: str = Field(..., min_length=1)
    project_id: str = Field(..., min_length=1)
    setup_plan_id: str = Field(..., min_length=1)
    server_id: str = Field(..., min_length=1)
    approval_status: Literal["approved"]
    approved_at: str = Field(..., min_length=1)
    plan_data: dict[str, Any]
    user_config: dict[str, Any] = Field(default_factory=dict)
    target_client: str = Field(..., min_length=1)
    overwrite_approved: bool = False

    @field_validator("job_id", "project_id", "setup_plan_id", "server_id", "target_client")
    @classmethod
    def _validate_identifier(cls, value: str) -> str:
        reject_shell_metacharacters(value, field_name="identifier")
        if not value:
            raise ValueError("Identifier must not be empty.")
        return value

    @field_validator("approved_at")
    @classmethod
    def _validate_approved_at(cls, value: str) -> str:
        reject_shell_metacharacters(value, field_name="approved_at")
        if not value.strip():
            raise ValueError("approved_at must be a non-empty timestamp string.")
        return value

    @model_validator(mode="after")
    def _validate_plan_data_approval(self) -> ApprovedJobPayload:
        plan_status = self.plan_data.get("status")
        if plan_status is not None and str(plan_status).strip().lower() != "approved":
            raise ValueError(
                f"plan_data.status must be 'approved' when provided, got {plan_status!r}."
            )
        return self

    @property
    def installation_method(self) -> str:
        """Return normalized installation method declared by plan_data."""
        raw = self.plan_data.get("installation_method", "unknown")
        return str(raw).strip().lower() if raw is not None else "unknown"

    @property
    def installation_target(self) -> str:
        """Return primary installation target from plan_data."""
        for key in ("installation_target", "package_name"):
            value = self.plan_data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return ""

    @property
    def server_name(self) -> str:
        """Return a stable human-readable server identifier for client config entries."""
        for key in ("server_identifier", "server_name", "package_name"):
            value = self.plan_data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return self.server_id


@dataclass(slots=True)
class PrerequisiteCheck:
    """Result of checking local runtime prerequisites for an adapter."""

    ok: bool
    runtime: str
    manager: str | None
    version: str | None
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class InstallResult:
    """Structured result returned by an installation adapter."""

    success: bool
    installation_method: str
    target: str
    installed_version: str | None
    install_path: str | None
    message: str
    error: str | None = None
    stdout_excerpt: str = ""
    stderr_excerpt: str = ""
    requires_user_action: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class InstallationAdapter(ABC):
    """Abstract base class for controlled MCP server installation adapters."""

    method: str

    @abstractmethod
    def check_prerequisites(self) -> PrerequisiteCheck:
        """Check whether required runtime and package manager tools are available."""

    @abstractmethod
    def validate_target(self, target: str) -> str:
        """Validate and return a safe normalized installation target."""

    @abstractmethod
    def install(
        self,
        target: str,
        *,
        install_dir: Path,
        timeout: float = 120.0,
        cancel_check: Callable[[], bool] | None = None,
    ) -> InstallResult:
        """Perform the controlled installation inside install_dir."""

    @abstractmethod
    def verify(
        self,
        target: str,
        *,
        install_dir: Path,
        timeout: float = 30.0,
    ) -> tuple[bool, str]:
        """Verify the installed target or endpoint is intact."""

    @abstractmethod
    def rollback(self, target: str, *, install_dir: Path) -> str:
        """Clean up artifacts created by this adapter on failure or cancellation."""
