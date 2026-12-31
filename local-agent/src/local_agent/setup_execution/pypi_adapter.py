"""Controlled PyPI package installation adapter using isolated virtual environments."""

from __future__ import annotations

import re
import shutil
import sys
from collections.abc import Callable
from pathlib import Path

from .base import (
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

PYPI_TARGET_RE = re.compile(
    r"^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?(==[A-Za-z0-9._+-]+)?$"
)
_MAX_PYPI_SPEC_LENGTH = 200


def _split_pypi_spec(target: str) -> tuple[str, str | None]:
    if "==" in target:
        name, version = target.split("==", 1)
        return name, version
    return target, None


def _venv_python_path(venv_dir: Path) -> Path:
    win_python = venv_dir / "Scripts" / "python.exe"
    if win_python.exists():
        return win_python
    posix_python = venv_dir / "bin" / "python"
    if posix_python.exists():
        return posix_python
    return win_python if sys.platform == "win32" else posix_python


class PypiAdapter(InstallationAdapter):
    """Installs approved PyPI MCP server packages into an isolated per-server venv."""

    method = "pypi"

    def __init__(
        self,
        *,
        command_runner: CommandRunner | None = None,
        which_fn: Callable[[str], str | None] | None = None,
        redactor: Callable[[str], str] | None = None,
    ) -> None:
        self._run: CommandRunner = command_runner or default_command_runner
        self._which: Callable[[str], str | None] = which_fn or shutil.which
        self._redactor = redactor

    def validate_target(self, target: str) -> str:
        reject_shell_metacharacters(target, field_name="PyPI package target")
        candidate = target.strip()
        if not candidate:
            raise InstallationValidationError("PyPI package target must not be empty.")
        if len(candidate) > _MAX_PYPI_SPEC_LENGTH:
            raise InstallationValidationError(
                f"PyPI package target exceeds max length ({_MAX_PYPI_SPEC_LENGTH})."
            )
        if candidate.startswith("-"):
            raise InstallationValidationError("PyPI package target must not start with '-'.")
        if ".." in candidate or "/" in candidate or "\\" in candidate:
            raise InstallationValidationError(
                "PyPI package target must be a simple package name, not a path or URL."
            )
        if "://" in candidate or "@" in candidate or ":" in candidate:
            raise InstallationValidationError(
                "PyPI package target must not contain URLs or VCS references."
            )
        if any(ch.isspace() for ch in candidate):
            raise InstallationValidationError("PyPI package target must not contain whitespace.")
        if not PYPI_TARGET_RE.fullmatch(candidate):
            raise InstallationValidationError(
                f"Invalid PyPI package specification: {candidate!r}."
            )
        return candidate

    def _resolve_target_dir(self, install_dir: Path, validated_target: str) -> Path:
        pkg_name, _ = _split_pypi_spec(validated_target)
        slug = sanitize_dir_segment(pkg_name.lower(), fallback="pypi")
        return ensure_contained_path(install_dir, install_dir / f"pypi_{slug}")

    def _find_python(self) -> str | None:
        for candidate in ("python", "python3"):
            found = self._which(candidate)
            if found:
                return found
        return sys.executable or None

    def check_prerequisites(self) -> PrerequisiteCheck:
        uv_bin = self._which("uv")
        if uv_bin:
            uv_res = self._run([uv_bin, "--version"], timeout=10.0)
            version = uv_res.stdout.strip() if uv_res.returncode == 0 else None
            return PrerequisiteCheck(
                ok=True,
                runtime="python",
                manager="uv",
                version=version,
                message=f"uv ({version or 'detected'}) is available for isolated installs.",
            )

        python_bin = self._find_python()
        if not python_bin:
            return PrerequisiteCheck(
                ok=False,
                runtime="python",
                manager=None,
                version=None,
                message="Neither 'uv' nor a Python interpreter was found.",
            )

        py_res = self._run([python_bin, "--version"], timeout=10.0)
        version = py_res.stdout.strip() if py_res.returncode == 0 else None
        return PrerequisiteCheck(
            ok=True,
            runtime="python",
            manager="pip",
            version=version,
            message=f"{version or 'Python'} is available for isolated venv installs.",
        )

    def _query_version(self, venv_python: Path, pkg_name: str, *, timeout: float) -> str | None:
        res = self._run(
            [
                str(venv_python),
                "-c",
                "import importlib.metadata, sys; print(importlib.metadata.version(sys.argv[1]))",
                pkg_name,
            ],
            timeout=timeout,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().splitlines()[0].strip()
        return None

    def install(
        self,
        target: str,
        *,
        install_dir: Path,
        timeout: float = 120.0,
        cancel_check: Callable[[], bool] | None = None,
    ) -> InstallResult:
        validated = self.validate_target(target)
        pkg_name, requested_version = _split_pypi_spec(validated)
        if cancel_check is not None and cancel_check():
            return InstallResult(
                success=False,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=None,
                message="Installation cancelled before creating virtual environment.",
                error="cancelled",
            )

        target_dir = self._resolve_target_dir(install_dir, validated)
        venv_dir = ensure_contained_path(target_dir, target_dir / ".venv")
        target_dir.mkdir(parents=True, exist_ok=True)

        uv_bin = self._which("uv")
        if uv_bin:
            venv_args = [uv_bin, "venv", str(venv_dir)]
        else:
            python_bin = self._find_python()
            if not python_bin:
                return InstallResult(
                    success=False,
                    installation_method=self.method,
                    target=validated,
                    installed_version=None,
                    install_path=str(target_dir),
                    message="Python interpreter is unavailable.",
                    error="Python interpreter not found.",
                )
            venv_args = [python_bin, "-m", "venv", str(venv_dir)]

        venv_res = self._run(venv_args, cwd=target_dir, timeout=timeout)
        if venv_res.returncode != 0:
            stdout_excerpt = redact_excerpt(venv_res.stdout, redactor=self._redactor)
            stderr_excerpt = redact_excerpt(venv_res.stderr, redactor=self._redactor)
            return InstallResult(
                success=False,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=str(target_dir),
                message=f"Failed to create isolated venv for '{validated}'.",
                error=stderr_excerpt or stdout_excerpt or f"exit code {venv_res.returncode}",
                stdout_excerpt=stdout_excerpt,
                stderr_excerpt=stderr_excerpt,
            )

        if cancel_check is not None and cancel_check():
            return InstallResult(
                success=False,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=str(target_dir),
                message="Installation cancelled after virtual environment creation.",
                error="cancelled",
            )

        venv_python = _venv_python_path(venv_dir)
        if uv_bin:
            install_args = [uv_bin, "pip", "install", "--python", str(venv_python), validated]
        else:
            install_args = [str(venv_python), "-m", "pip", "install", validated]

        install_res = self._run(install_args, cwd=target_dir, timeout=timeout)
        stdout_excerpt = redact_excerpt(install_res.stdout, redactor=self._redactor)
        stderr_excerpt = redact_excerpt(install_res.stderr, redactor=self._redactor)
        if install_res.returncode != 0:
            return InstallResult(
                success=False,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=str(target_dir),
                message=f"PyPI install failed for '{validated}' (exit code {install_res.returncode}).",
                error=stderr_excerpt or stdout_excerpt or f"exit code {install_res.returncode}",
                stdout_excerpt=stdout_excerpt,
                stderr_excerpt=stderr_excerpt,
            )

        installed_version = (
            self._query_version(venv_python, pkg_name, timeout=min(timeout, 15.0))
            or requested_version
        )
        return InstallResult(
            success=True,
            installation_method=self.method,
            target=validated,
            installed_version=installed_version,
            install_path=str(target_dir),
            message=(
                f"Installed PyPI package '{pkg_name}'"
                f"{f' v{installed_version}' if installed_version else ''} "
                f"into isolated venv '{venv_dir}'."
            ),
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
        validated = self.validate_target(target)
        pkg_name, _ = _split_pypi_spec(validated)
        target_dir = self._resolve_target_dir(install_dir, validated)
        venv_dir = target_dir / ".venv"
        venv_python = _venv_python_path(venv_dir)
        if not venv_python.exists():
            return False, f"Isolated venv Python not found at '{venv_python}'."
        version = self._query_version(venv_python, pkg_name, timeout=timeout)
        if version is None:
            return False, f"Could not verify installed distribution '{pkg_name}' in '{venv_dir}'."
        return True, f"Verified PyPI package '{pkg_name}' v{version} in '{venv_dir}'."

    def rollback(self, target: str, *, install_dir: Path) -> str:
        validated = self.validate_target(target)
        target_dir = self._resolve_target_dir(install_dir, validated)
        if target_dir.is_symlink():
            raise InstallationValidationError(
                f"Refusing to remove symlink rollback target '{target_dir}'."
            )
        if not target_dir.exists():
            return f"No PyPI artifacts to clean up at '{target_dir}'."
        shutil.rmtree(target_dir)
        return f"Removed isolated PyPI directory '{target_dir}'."
