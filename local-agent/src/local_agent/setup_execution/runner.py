"""Controlled lifecycle runner for approved MCP setup jobs."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .base import (
    ApprovedJobPayload,
    InstallationAdapter,
    InstallationValidationError,
    InstallResult,
    ensure_contained_path,
    redact_excerpt,
    sanitize_dir_segment,
)
from .registry import get_adapter


def _find_missing_required_secrets(
    plan_data: dict[str, Any],
    user_config: dict[str, Any],
) -> list[str]:
    """Return NAMES only of required secret env vars not supplied in user_config."""
    requirements = plan_data.get("required_env_vars")
    if not isinstance(requirements, list):
        return []

    supplied_sources: list[dict[str, Any]] = [user_config]
    for container_key in ("env", "secret_env_vars", "secrets"):
        nested = user_config.get(container_key)
        if isinstance(nested, dict):
            supplied_sources.append(nested)

    missing: list[str] = []
    for item in requirements:
        if not isinstance(item, dict):
            continue
        if not item.get("required", True):
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        clean_name = name.strip()
        present = any(
            isinstance(src.get(clean_name), str) and bool(src.get(clean_name, "").strip())
            for src in supplied_sources
        )
        if not present:
            missing.append(clean_name)
    return missing


class JobExecutor:
    """Executes explicitly approved MCP setup jobs through a safe, auditable lifecycle.

    Supports duck-typed ``config_manager`` injection implementing any of:
    - ``configure_server(target_client, server_name, install_result, plan_data,
      user_config, overwrite_approved) -> dict[str, Any]``
    - ``apply_server_config(...)`` (same signature)
    - ``generate_entry(...)`` / ``validate_entry(...)`` / ``backup(...)`` / ``write_entry(...)``
    - optional ``verify_config(target_client, server_name) -> tuple[bool, str] | bool``
    """

    def __init__(
        self,
        install_base_dir: Path | str,
        *,
        config_manager: Any = None,
        adapter_factory: Callable[[str], InstallationAdapter] | None = None,
        redactor: Callable[[str], str] | None = None,
        execution_timeout: float = 120.0,
    ) -> None:
        self.install_base_dir = Path(install_base_dir)
        self.config_manager = config_manager
        self._adapter_factory: Callable[[str], InstallationAdapter] = adapter_factory or (
            lambda method: get_adapter(method, redactor=redactor)
        )
        self._redactor = redactor
        self.execution_timeout = execution_timeout

    def _redact(self, text: str, *, max_chars: int = 1000) -> str:
        return redact_excerpt(text, redactor=self._redactor, max_chars=max_chars)

    async def _emit(
        self,
        report_update: Callable[..., Any] | None,
        *,
        job_id: str | None,
        status: str,
        stage: str,
        progress: int,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        if report_update is None:
            return
        event: dict[str, Any] = {
            "job_id": job_id,
            "status": status,
            "stage": stage,
            "progress": progress,
            "message": self._redact(message),
            "details": details or {},
        }
        outcome = report_update(event)
        if inspect.isawaitable(outcome):
            await outcome

    @staticmethod
    def _check_cancelled(is_cancelled: Callable[[], bool] | None) -> bool:
        return bool(is_cancelled()) if is_cancelled is not None else False

    def _build_result(
        self,
        *,
        job_id: str | None,
        status: str,
        stage: str,
        progress: int,
        message: str,
        installation_method: str | None = None,
        target: str | None = None,
        installed_version: str | None = None,
        install_path: str | None = None,
        error: str | None = None,
        requires_user_action: bool = False,
        user_action_reasons: list[str] | None = None,
        config_path: str | None = None,
        backup_path: str | None = None,
        rollback_message: str | None = None,
    ) -> dict[str, Any]:
        return {
            "job_id": job_id,
            "status": status,
            "stage": stage,
            "progress": progress,
            "installation_method": installation_method,
            "target": target,
            "installed_version": installed_version,
            "install_path": install_path,
            "message": self._redact(message),
            "error": self._redact(error) if error else None,
            "requires_user_action": requires_user_action,
            "user_action_reasons": [self._redact(r, max_chars=400) for r in (user_action_reasons or [])],
            "config_path": config_path,
            "backup_path": backup_path,
            "rollback_message": self._redact(rollback_message) if rollback_message else None,
        }

    def _invoke_config_manager(
        self,
        payload: ApprovedJobPayload,
        install_result: InstallResult,
        overwrite_approved: bool,
    ) -> dict[str, Any]:
        cm = self.config_manager
        if cm is None:
            return {"applied": False}

        kwargs = {
            "target_client": payload.target_client,
            "server_name": payload.server_name,
            "install_result": install_result,
            "plan_data": payload.plan_data,
            "user_config": payload.user_config,
            "overwrite_approved": overwrite_approved,
        }

        for method_name in ("configure_server", "apply_server_config"):
            fn = getattr(cm, method_name, None)
            if callable(fn):
                outcome = fn(**kwargs)
                return outcome if isinstance(outcome, dict) else {"applied": bool(outcome)}

        generate_entry = getattr(cm, "generate_entry", None)
        write_entry = getattr(cm, "write_entry", None)
        if callable(generate_entry) and callable(write_entry):
            entry = generate_entry(
                server_name=payload.server_name,
                install_result=install_result,
                plan_data=payload.plan_data,
                user_config=payload.user_config,
            )
            validate_entry = getattr(cm, "validate_entry", None)
            if callable(validate_entry):
                validate_entry(entry)
            backup_path: str | None = None
            backup_fn = getattr(cm, "backup", None)
            if callable(backup_fn):
                backup_out = backup_fn(target_client=payload.target_client)
                backup_path = str(backup_out) if backup_out else None
            write_out = write_entry(
                target_client=payload.target_client,
                server_name=payload.server_name,
                entry=entry,
                overwrite_approved=overwrite_approved,
            )
            if isinstance(write_out, dict):
                write_out.setdefault("backup_path", backup_path)
                return write_out
            return {
                "applied": True,
                "config_path": str(write_out) if write_out else None,
                "backup_path": backup_path,
            }

        raise InstallationValidationError(
            "Injected config_manager does not implement a supported configuration interface."
        )

    def _verify_config_manager(self, payload: ApprovedJobPayload) -> tuple[bool, str]:
        cm = self.config_manager
        if cm is None:
            return True, "No config manager configured."
        verify_fn = getattr(cm, "verify_config", None)
        if not callable(verify_fn):
            return True, "Config manager does not require extra verification."
        outcome = verify_fn(target_client=payload.target_client, server_name=payload.server_name)
        if isinstance(outcome, tuple) and len(outcome) == 2:
            return bool(outcome[0]), str(outcome[1])
        return bool(outcome), "Client configuration verified." if outcome else "Client configuration unreadable."

    async def execute(
        self,
        job_payload: dict[str, Any] | ApprovedJobPayload,
        report_update: Callable[..., Any] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """Run the full approved job lifecycle and return a redacted result dictionary."""
        raw_job_id = (
            job_payload.job_id
            if isinstance(job_payload, ApprovedJobPayload)
            else str(job_payload.get("job_id")) if isinstance(job_payload, dict) and job_payload.get("job_id") else None
        )

        # Stage 1: validating (10%)
        await self._emit(
            report_update,
            job_id=raw_job_id,
            status="validating",
            stage="validating",
            progress=10,
            message="Validating approved setup job payload and prerequisites.",
        )

        try:
            payload = (
                job_payload
                if isinstance(job_payload, ApprovedJobPayload)
                else ApprovedJobPayload.model_validate(job_payload)
            )
        except ValidationError as exc:
            err = f"Rejected unapproved or invalid job payload: {exc}"
            await self._emit(
                report_update,
                job_id=raw_job_id,
                status="failed",
                stage="validating",
                progress=10,
                message=err,
            )
            return self._build_result(
                job_id=raw_job_id,
                status="failed",
                stage="validating",
                progress=10,
                message="Job payload failed approval validation.",
                error=err,
            )

        if self._check_cancelled(is_cancelled):
            await self._emit(
                report_update,
                job_id=payload.job_id,
                status="cancelled",
                stage="validating",
                progress=10,
                message="Job cancelled during validation.",
            )
            return self._build_result(
                job_id=payload.job_id,
                status="cancelled",
                stage="validating",
                progress=10,
                message="Job cancelled during validation.",
            )

        method = payload.installation_method
        raw_target = payload.installation_target
        try:
            adapter = self._adapter_factory(method)
            target = adapter.validate_target(raw_target)
        except InstallationValidationError as exc:
            err = str(exc)
            await self._emit(
                report_update,
                job_id=payload.job_id,
                status="failed",
                stage="validating",
                progress=10,
                message=err,
            )
            return self._build_result(
                job_id=payload.job_id,
                status="failed",
                stage="validating",
                progress=10,
                installation_method=method,
                target=raw_target or None,
                message="Installation method or target validation failed.",
                error=err,
            )

        prereq = await asyncio.to_thread(adapter.check_prerequisites)
        if not prereq.ok:
            await self._emit(
                report_update,
                job_id=payload.job_id,
                status="failed",
                stage="validating",
                progress=10,
                message=prereq.message,
                details={"prerequisite": prereq.to_dict()},
            )
            return self._build_result(
                job_id=payload.job_id,
                status="failed",
                stage="validating",
                progress=10,
                installation_method=method,
                target=target,
                message="Required runtime prerequisite is missing.",
                error=prereq.message,
            )

        # Stage 2: installing (35%)
        if self._check_cancelled(is_cancelled):
            await self._emit(
                report_update,
                job_id=payload.job_id,
                status="cancelled",
                stage="installing",
                progress=35,
                message="Job cancelled before installation started.",
            )
            return self._build_result(
                job_id=payload.job_id,
                status="cancelled",
                stage="installing",
                progress=35,
                installation_method=method,
                target=target,
                message="Job cancelled before installation started.",
            )

        server_dir = ensure_contained_path(
            self.install_base_dir,
            self.install_base_dir / sanitize_dir_segment(payload.server_id, fallback="server"),
        )
        await self._emit(
            report_update,
            job_id=payload.job_id,
            status="installing",
            stage="installing",
            progress=35,
            message=f"Executing '{method}' installation for '{target}'.",
            details={"prerequisite": prereq.to_dict()},
        )

        install_result = await asyncio.to_thread(
            adapter.install,
            target,
            install_dir=server_dir,
            timeout=self.execution_timeout,
            cancel_check=is_cancelled,
        )

        if self._check_cancelled(is_cancelled) or install_result.error == "cancelled":
            rollback_msg = await asyncio.to_thread(adapter.rollback, target, install_dir=server_dir)
            await self._emit(
                report_update,
                job_id=payload.job_id,
                status="cancelled",
                stage="installing",
                progress=35,
                message=f"Job cancelled during installation. {rollback_msg}",
            )
            return self._build_result(
                job_id=payload.job_id,
                status="cancelled",
                stage="installing",
                progress=35,
                installation_method=method,
                target=target,
                message="Job cancelled during installation.",
                rollback_message=rollback_msg,
            )

        if not install_result.success:
            rollback_msg = await asyncio.to_thread(adapter.rollback, target, install_dir=server_dir)
            err = install_result.error or install_result.message
            await self._emit(
                report_update,
                job_id=payload.job_id,
                status="failed",
                stage="installing",
                progress=35,
                message=f"Installation failed. {rollback_msg}",
                details={"error": self._redact(err)},
            )
            return self._build_result(
                job_id=payload.job_id,
                status="failed",
                stage="installing",
                progress=35,
                installation_method=method,
                target=target,
                installed_version=install_result.installed_version,
                install_path=install_result.install_path,
                message=install_result.message,
                error=err,
                requires_user_action=install_result.requires_user_action,
                rollback_message=rollback_msg,
            )

        # Stage 3: configuring (70%)
        action_reasons: list[str] = []
        requires_user_action = install_result.requires_user_action
        if requires_user_action:
            action_reasons.append(install_result.message)

        config_path: str | None = None
        backup_path: str | None = None
        config_applied = False

        if self._check_cancelled(is_cancelled):
            rollback_msg = await asyncio.to_thread(adapter.rollback, target, install_dir=server_dir)
            await self._emit(
                report_update,
                job_id=payload.job_id,
                status="cancelled",
                stage="configuring",
                progress=70,
                message=f"Job cancelled before configuring client. {rollback_msg}",
            )
            return self._build_result(
                job_id=payload.job_id,
                status="cancelled",
                stage="configuring",
                progress=70,
                installation_method=method,
                target=target,
                message="Job cancelled before configuring client.",
                rollback_message=rollback_msg,
            )

        await self._emit(
            report_update,
            job_id=payload.job_id,
            status="configuring",
            stage="configuring",
            progress=70,
            message=f"Preparing client configuration for '{payload.target_client}'.",
        )

        missing_secrets = _find_missing_required_secrets(payload.plan_data, payload.user_config)
        overwrite_approved = payload.overwrite_approved or bool(
            payload.user_config.get("overwrite_approved", False)
        )

        if missing_secrets:
            requires_user_action = True
            names = ", ".join(missing_secrets)
            action_reasons.append(
                f"Required secret environment variable(s) must be supplied before writing "
                f"final client configuration: {names}."
            )

        if self.config_manager is not None and not missing_secrets:
            try:
                cfg_out = await asyncio.to_thread(
                    self._invoke_config_manager,
                    payload,
                    install_result,
                    overwrite_approved,
                )
            except Exception as exc:  # noqa: BLE001 — duck-typed config_manager boundary
                rollback_msg = await asyncio.to_thread(
                    adapter.rollback, target, install_dir=server_dir
                )
                err = f"Configuration failed: {exc}"
                await self._emit(
                    report_update,
                    job_id=payload.job_id,
                    status="failed",
                    stage="configuring",
                    progress=70,
                    message=err,
                )
                return self._build_result(
                    job_id=payload.job_id,
                    status="failed",
                    stage="configuring",
                    progress=70,
                    installation_method=method,
                    target=target,
                    installed_version=install_result.installed_version,
                    install_path=install_result.install_path,
                    message="Failed to update MCP client configuration.",
                    error=err,
                    rollback_message=rollback_msg,
                )

            config_path = str(cfg_out["config_path"]) if cfg_out.get("config_path") else None
            backup_path = str(cfg_out["backup_path"]) if cfg_out.get("backup_path") else None
            if cfg_out.get("requires_user_action"):
                requires_user_action = True
                reason = str(
                    cfg_out.get("reason")
                    or cfg_out.get("message")
                    or "Explicit approval is required to update the existing client configuration."
                )
                action_reasons.append(reason)
            else:
                config_applied = bool(cfg_out.get("applied", True))

        # Stage 4: verifying (90%)
        await self._emit(
            report_update,
            job_id=payload.job_id,
            status="verifying",
            stage="verifying",
            progress=90,
            message="Verifying installation integrity and configuration readability.",
        )

        verify_ok, verify_msg = await asyncio.to_thread(
            adapter.verify,
            target,
            install_dir=server_dir,
            timeout=min(self.execution_timeout, 30.0),
        )
        if not verify_ok:
            rollback_msg = await asyncio.to_thread(adapter.rollback, target, install_dir=server_dir)
            await self._emit(
                report_update,
                job_id=payload.job_id,
                status="failed",
                stage="verifying",
                progress=90,
                message=f"Verification failed: {verify_msg}",
            )
            return self._build_result(
                job_id=payload.job_id,
                status="failed",
                stage="verifying",
                progress=90,
                installation_method=method,
                target=target,
                installed_version=install_result.installed_version,
                install_path=install_result.install_path,
                message="Post-install verification failed.",
                error=verify_msg,
                config_path=config_path,
                backup_path=backup_path,
                rollback_message=rollback_msg,
            )

        if config_applied:
            cfg_ok, cfg_msg = await asyncio.to_thread(self._verify_config_manager, payload)
            if not cfg_ok:
                await self._emit(
                    report_update,
                    job_id=payload.job_id,
                    status="failed",
                    stage="verifying",
                    progress=90,
                    message=f"Configuration verification failed: {cfg_msg}",
                )
                return self._build_result(
                    job_id=payload.job_id,
                    status="failed",
                    stage="verifying",
                    progress=90,
                    installation_method=method,
                    target=target,
                    installed_version=install_result.installed_version,
                    install_path=install_result.install_path,
                    message="Client configuration verification failed.",
                    error=cfg_msg,
                    config_path=config_path,
                    backup_path=backup_path,
                )

        # Stage 5: requires_user_action (95%) or completed (100%)
        if requires_user_action:
            final_msg = "Installation succeeded, but user action is required to finish setup."
            await self._emit(
                report_update,
                job_id=payload.job_id,
                status="requires_user_action",
                stage="requires_user_action",
                progress=95,
                message=final_msg,
                details={"reasons": [self._redact(r, max_chars=400) for r in action_reasons]},
            )
            return self._build_result(
                job_id=payload.job_id,
                status="requires_user_action",
                stage="requires_user_action",
                progress=95,
                installation_method=method,
                target=target,
                installed_version=install_result.installed_version,
                install_path=install_result.install_path,
                message=final_msg,
                requires_user_action=True,
                user_action_reasons=action_reasons,
                config_path=config_path,
                backup_path=backup_path,
            )

        final_msg = f"{install_result.message} {verify_msg}".strip()
        await self._emit(
            report_update,
            job_id=payload.job_id,
            status="completed",
            stage="completed",
            progress=100,
            message=final_msg,
        )
        return self._build_result(
            job_id=payload.job_id,
            status="completed",
            stage="completed",
            progress=100,
            installation_method=method,
            target=target,
            installed_version=install_result.installed_version,
            install_path=install_result.install_path,
            message=final_msg,
            config_path=config_path,
            backup_path=backup_path,
        )
