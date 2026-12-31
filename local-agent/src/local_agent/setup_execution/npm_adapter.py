"""Controlled npm package installation adapter."""

from __future__ import annotations

import json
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
    ensure_contained_path,
    redact_excerpt,
    reject_shell_metacharacters,
    sanitize_dir_segment,
)

NPM_PACKAGE_RE = re.compile(
    r"^(@[a-z0-9-~][a-z0-9-._~]*/)?[a-z0-9-~][a-z0-9-._~]*(@[a-zA-Z0-9._-]+)?$"
)
_MAX_NPM_SPEC_LENGTH = 214


def _split_npm_spec(target: str) -> tuple[str, str | None]:
    """Split an npm spec like '@scope/pkg@1.2.3' into (package_name, version)."""
    if target.startswith("@"):
        slash_idx = target.find("/")
        version_at = target.find("@", slash_idx + 1)
        if version_at == -1:
            return target, None
        return target[:version_at], target[version_at + 1 :]
    if "@" in target:
        name, version = target.split("@", 1)
        return name, version
    return target, None


class NpmAdapter(InstallationAdapter):
    """Installs approved npm MCP server packages into an isolated prefix directory."""

    method = "npm"

    def __init__(
        self,
        *,
        allowed_scopes: set[str] | None = None,
        command_runner: CommandRunner | None = None,
        which_fn: Callable[[str], str | None] | None = None,
        redactor: Callable[[str], str] | None = None,
    ) -> None:
        self.allowed_scopes: set[str] | None = (
            {scope.strip().lower() for scope in allowed_scopes}
            if allowed_scopes is not None
            else None
        )
        self._run: CommandRunner = command_runner or default_command_runner
        self._which: Callable[[str], str | None] = which_fn or shutil.which
        self._redactor = redactor

    def validate_target(self, target: str) -> str:
        reject_shell_metacharacters(target, field_name="npm package target")
        candidate = target.strip()
        if not candidate:
            raise InstallationValidationError("npm package target must not be empty.")
        if len(candidate) > _MAX_NPM_SPEC_LENGTH:
            raise InstallationValidationError(
                f"npm package target exceeds max length ({_MAX_NPM_SPEC_LENGTH})."
            )
        if candidate.startswith("-"):
            raise InstallationValidationError("npm package target must not start with '-'.")
        if ".." in candidate:
            raise InstallationValidationError("npm package target must not contain '..'.")
        if any(ch.isspace() for ch in candidate):
            raise InstallationValidationError("npm package target must not contain whitespace.")
        if not NPM_PACKAGE_RE.fullmatch(candidate):
            raise InstallationValidationError(
                f"Invalid npm package specification: {candidate!r}."
            )

        pkg_name, _ = _split_npm_spec(candidate)
        if self.allowed_scopes is not None:
            if pkg_name.startswith("@"):
                scope = pkg_name.split("/", 1)[0].lower()
                if scope not in self.allowed_scopes:
                    raise InstallationValidationError(
                        f"npm package scope '{scope}' is not in the allowed scopes allowlist."
                    )
            elif "" not in self.allowed_scopes:
                raise InstallationValidationError(
                    "Unscoped npm packages are not permitted when allowed_scopes is configured."
                )

        return candidate

    def _resolve_target_dir(self, install_dir: Path, validated_target: str) -> Path:
        pkg_name, _ = _split_npm_spec(validated_target)
        slug = sanitize_dir_segment(pkg_name.replace("@", "").replace("/", "__"), fallback="npm")
        return ensure_contained_path(install_dir, install_dir / f"npm_{slug}")

    def _read_installed_version(self, target_dir: Path, pkg_name: str) -> str | None:
        pkg_json = target_dir / "node_modules" / Path(*pkg_name.split("/")) / "package.json"
        try:
            resolved = ensure_contained_path(target_dir, pkg_json)
        except InstallationValidationError:
            return None
        if not resolved.is_file():
            return None
        try:
            data = json.loads(resolved.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        version = data.get("version")
        return str(version) if isinstance(version, str) and version.strip() else None

    def check_prerequisites(self) -> PrerequisiteCheck:
        node_bin = self._which("node")
        npm_bin = self._which("npm")
        if not node_bin:
            return PrerequisiteCheck(
                ok=False,
                runtime="node",
                manager="npm" if npm_bin else None,
                version=None,
                message="Node.js ('node') was not found on PATH.",
            )
        if not npm_bin:
            return PrerequisiteCheck(
                ok=False,
                runtime="node",
                manager=None,
                version=None,
                message="npm ('npm') was not found on PATH.",
            )

        node_res = self._run([node_bin, "--version"], timeout=10.0)
        version = node_res.stdout.strip() if node_res.returncode == 0 else None
        return PrerequisiteCheck(
            ok=True,
            runtime="node",
            manager="npm",
            version=version,
            message=f"Node.js {version or 'detected'} and npm are available.",
        )

    def install(
        self,
        target: str,
        *,
        install_dir: Path,
        timeout: float = 120.0,
        cancel_check: Callable[[], bool] | None = None,
    ) -> InstallResult:
        validated = self.validate_target(target)
        pkg_name, requested_version = _split_npm_spec(validated)
        if cancel_check is not None and cancel_check():
            return InstallResult(
                success=False,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=None,
                message="Installation cancelled before npm install started.",
                error="cancelled",
            )

        npm_bin = self._which("npm") or "npm"
        target_dir = self._resolve_target_dir(install_dir, validated)
        target_dir.mkdir(parents=True, exist_ok=True)

        args = [
            npm_bin,
            "install",
            "--no-audit",
            "--no-fund",
            "--ignore-scripts",
            "--prefix",
            str(target_dir),
            validated,
        ]
        result = self._run(args, cwd=target_dir, timeout=timeout)
        stdout_excerpt = redact_excerpt(result.stdout, redactor=self._redactor)
        stderr_excerpt = redact_excerpt(result.stderr, redactor=self._redactor)

        if result.returncode != 0:
            return InstallResult(
                success=False,
                installation_method=self.method,
                target=validated,
                installed_version=None,
                install_path=str(target_dir),
                message=f"npm install failed for '{validated}' (exit code {result.returncode}).",
                error=stderr_excerpt or stdout_excerpt or f"exit code {result.returncode}",
                stdout_excerpt=stdout_excerpt,
                stderr_excerpt=stderr_excerpt,
            )

        installed_version = self._read_installed_version(target_dir, pkg_name) or requested_version
        return InstallResult(
            success=True,
            installation_method=self.method,
            target=validated,
            installed_version=installed_version,
            install_path=str(target_dir),
            message=(
                f"Installed npm package '{pkg_name}'"
                f"{f' v{installed_version}' if installed_version else ''} "
                "with lifecycle scripts disabled."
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
        del timeout
        validated = self.validate_target(target)
        pkg_name, _ = _split_npm_spec(validated)
        target_dir = self._resolve_target_dir(install_dir, validated)
        version = self._read_installed_version(target_dir, pkg_name)
        if version is None:
            pkg_json = target_dir / "node_modules" / Path(*pkg_name.split("/")) / "package.json"
            if not pkg_json.is_file():
                return (
                    False,
                    f"npm package '{pkg_name}' metadata not found in '{target_dir}'.",
                )
        suffix = f" v{version}" if version else ""
        return True, f"Verified npm package '{pkg_name}'{suffix} in '{target_dir}'."

    def rollback(self, target: str, *, install_dir: Path) -> str:
        validated = self.validate_target(target)
        target_dir = self._resolve_target_dir(install_dir, validated)
        if target_dir.is_symlink():
            raise InstallationValidationError(
                f"Refusing to remove symlink rollback target '{target_dir}'."
            )
        if not target_dir.exists():
            return f"No npm artifacts to clean up at '{target_dir}'."
        shutil.rmtree(target_dir)
        return f"Removed isolated npm directory '{target_dir}'."
