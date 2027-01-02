"""Safe, atomic MCP client configuration manager with backup and rollback."""

from __future__ import annotations

import copy
import json
import logging
import os
import tempfile
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from .client_adapters import (
    derive_server_entry_key,
    get_client_adapter,
    validate_config_schema,
)
from .credentials import CredentialStore, get_missing_secret_names

logger = logging.getLogger(__name__)

ConfigStatus = Literal["configured", "requires_user_action", "failed"]


@dataclass(slots=True)
class ConfigOperationResult:
    """Outcome of applying an MCP server configuration update."""

    success: bool
    client_id: str
    config_path: str
    backup_path: str | None
    server_entry_key: str
    status: ConfigStatus
    missing_credentials: list[str] = field(default_factory=list)
    validation_errors: list[str] = field(default_factory=list)
    message: str = ""


def _atomic_write_bytes(target_path: Path, content: bytes) -> None:
    """Write ``content`` to ``target_path`` atomically via temp file + fsync + replace."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target_path.parent,
            prefix=f".{target_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(content)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def _extract_env_var_specs(plan_data: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    raw = plan_data.get("required_env_vars")
    if raw is None:
        raw = plan_data.get("env_vars")
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    return [item for item in raw if isinstance(item, Mapping)]


def _extract_env_var_names(env_specs: Sequence[Mapping[str, Any]]) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for spec in env_specs:
        raw_name = spec.get("name")
        if not isinstance(raw_name, str):
            continue
        name = raw_name.strip()
        if not name or name in seen:
            continue
        seen.add(name)
        names.append(name)
    return names


class ConfigManager:
    """Coordinates credential checks, backups, schema validation, and atomic config writes."""

    def __init__(
        self,
        backup_dir: Path | None = None,
        credential_store: CredentialStore | None = None,
    ) -> None:
        self.backup_dir = (
            Path(backup_dir).expanduser()
            if backup_dir is not None
            else Path.home() / ".universal-mcp-agent" / "backups"
        )
        self.credential_store = (
            credential_store if credential_store is not None else CredentialStore()
        )

    def _create_backup(self, client_id: str, config_path: Path) -> Path:
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        backup_name = f"{client_id}_{timestamp}_{uuid.uuid4().hex[:8]}.bak.json"
        backup_path = self.backup_dir / backup_name
        raw_bytes = config_path.read_bytes()
        _atomic_write_bytes(backup_path, raw_bytes)
        logger.info("Created config backup for '%s' at %s.", client_id, backup_path)
        return backup_path

    def configure_server(
        self,
        *,
        target_client: str,
        server_name: str,
        install_result: Any,
        plan_data: Mapping[str, Any],
        user_config: Mapping[str, Any],
        overwrite_approved: bool = False,
    ) -> dict[str, Any]:
        """Adapter method matching JobExecutor's config_manager interface."""
        _ = server_name
        if hasattr(install_result, "to_dict") and callable(install_result.to_dict):
            install_dict = install_result.to_dict()
        elif hasattr(install_result, "model_dump") and callable(install_result.model_dump):
            install_dict = install_result.model_dump()
        elif hasattr(install_result, "__dict__"):
            install_dict = vars(install_result)
        else:
            install_dict = dict(install_result)
        outcome = self.apply_configuration(
            plan_data=plan_data,
            install_result=install_dict,
            user_config=user_config,
            target_client=target_client,
            overwrite_approved=overwrite_approved,
        )
        return {
            "applied": outcome.success and outcome.status == "configured",
            "status": outcome.status,
            "client_id": outcome.client_id,
            "config_path": outcome.config_path or None,
            "backup_path": outcome.backup_path,
            "server_entry_key": outcome.server_entry_key,
            "missing_credentials": outcome.missing_credentials,
            "validation_errors": outcome.validation_errors,
            "message": outcome.message,
        }

    def apply_configuration(
        self,
        plan_data: Mapping[str, Any],
        install_result: Mapping[str, Any],
        user_config: Mapping[str, Any],
        *,
        target_client: str = "vscode",
        config_path_override: Path | None = None,
        overwrite_approved: bool = False,
    ) -> ConfigOperationResult:
        """Merge a validated MCP server entry into the target client config atomically."""
        try:
            adapter = get_client_adapter(target_client, override_path=config_path_override)
        except ValueError as exc:
            return ConfigOperationResult(
                success=False,
                client_id=str(target_client),
                config_path=str(config_path_override) if config_path_override else "",
                backup_path=None,
                server_entry_key="",
                status="failed",
                validation_errors=[str(exc)],
                message=str(exc),
            )

        config_path = adapter.config_path()
        top_key = adapter.top_level_key
        server_entry_key = derive_server_entry_key(plan_data)
        server_key = str(
            plan_data.get("server_identifier")
            or plan_data.get("server_key")
            or server_entry_key
        ).strip()

        env_specs = _extract_env_var_specs(plan_data)
        env_var_names = _extract_env_var_names(env_specs)
        credential_statuses = self.credential_store.check_required_env_vars(server_key, env_specs)
        missing_credentials = get_missing_secret_names(credential_statuses)

        existing_data: dict[str, Any] = {}
        file_existed = config_path.exists()
        if file_existed:
            try:
                raw_text = config_path.read_text(encoding="utf-8")
                parsed = json.loads(raw_text)
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                err_msg = (
                    f"Existing configuration file '{config_path}' could not be parsed as "
                    f"valid JSON ({type(exc).__name__}); refusing to overwrite."
                )
                return ConfigOperationResult(
                    success=False,
                    client_id=adapter.client_id,
                    config_path=str(config_path),
                    backup_path=None,
                    server_entry_key=server_entry_key,
                    status="failed",
                    missing_credentials=missing_credentials,
                    validation_errors=[err_msg],
                    message=err_msg,
                )

            if not isinstance(parsed, dict):
                err_msg = (
                    f"Existing configuration file '{config_path}' root must be a JSON object; "
                    "refusing to overwrite."
                )
                return ConfigOperationResult(
                    success=False,
                    client_id=adapter.client_id,
                    config_path=str(config_path),
                    backup_path=None,
                    server_entry_key=server_entry_key,
                    status="failed",
                    missing_credentials=missing_credentials,
                    validation_errors=[err_msg],
                    message=err_msg,
                )
            existing_data = parsed

        existing_servers = existing_data.get(top_key)
        if existing_servers is not None and not isinstance(existing_servers, dict):
            err_msg = (
                f"Existing top-level key '{top_key}' in '{config_path}' is not a JSON object; "
                "refusing to overwrite."
            )
            return ConfigOperationResult(
                success=False,
                client_id=adapter.client_id,
                config_path=str(config_path),
                backup_path=None,
                server_entry_key=server_entry_key,
                status="failed",
                missing_credentials=missing_credentials,
                validation_errors=[err_msg],
                message=err_msg,
            )

        if (
            isinstance(existing_servers, dict)
            and server_entry_key in existing_servers
            and not overwrite_approved
        ):
            return ConfigOperationResult(
                success=False,
                client_id=adapter.client_id,
                config_path=str(config_path),
                backup_path=None,
                server_entry_key=server_entry_key,
                status="requires_user_action",
                missing_credentials=missing_credentials,
                message=(
                    f"Server entry '{server_entry_key}' already exists in '{config_path}'. "
                    "Explicit overwrite approval is required."
                ),
            )

        try:
            server_entry = adapter.build_server_entry(
                plan_data,
                install_result,
                user_config,
                env_var_names,
            )
        except (ValueError, TypeError) as exc:
            return ConfigOperationResult(
                success=False,
                client_id=adapter.client_id,
                config_path=str(config_path),
                backup_path=None,
                server_entry_key=server_entry_key,
                status="failed",
                missing_credentials=missing_credentials,
                validation_errors=[str(exc)],
                message=str(exc),
            )

        merged = copy.deepcopy(existing_data)
        if top_key not in merged:
            merged[top_key] = {}
        merged[top_key][server_entry_key] = server_entry

        validation_errors = validate_config_schema(merged, top_key)
        if validation_errors:
            return ConfigOperationResult(
                success=False,
                client_id=adapter.client_id,
                config_path=str(config_path),
                backup_path=None,
                server_entry_key=server_entry_key,
                status="failed",
                missing_credentials=missing_credentials,
                validation_errors=validation_errors,
                message="Merged configuration failed schema validation.",
            )

        backup_path: Path | None = None
        if file_existed:
            try:
                backup_path = self._create_backup(adapter.client_id, config_path)
            except OSError as exc:
                err_msg = f"Failed to create configuration backup ({type(exc).__name__})."
                return ConfigOperationResult(
                    success=False,
                    client_id=adapter.client_id,
                    config_path=str(config_path),
                    backup_path=None,
                    server_entry_key=server_entry_key,
                    status="failed",
                    missing_credentials=missing_credentials,
                    validation_errors=[err_msg],
                    message=err_msg,
                )

        serialized = (json.dumps(merged, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

        try:
            _atomic_write_bytes(config_path, serialized)
        except OSError as exc:
            err_msg = f"Atomic configuration write failed ({type(exc).__name__})."
            if backup_path is not None:
                self.rollback(backup_path, config_path)
            return ConfigOperationResult(
                success=False,
                client_id=adapter.client_id,
                config_path=str(config_path),
                backup_path=str(backup_path) if backup_path else None,
                server_entry_key=server_entry_key,
                status="failed",
                missing_credentials=missing_credentials,
                validation_errors=[err_msg],
                message=err_msg,
            )

        # Post-write verification with automatic rollback on failure.
        try:
            verify_text = config_path.read_text(encoding="utf-8")
            verified = json.loads(verify_text)
            verify_errors = validate_config_schema(verified, top_key)
            if verify_errors:
                raise ValueError("; ".join(verify_errors))
            if verified.get(top_key, {}).get(server_entry_key) != server_entry:
                raise ValueError("Written server entry did not match expected configuration.")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            logger.error(
                "Post-write verification failed for '%s' (%s); attempting rollback.",
                config_path,
                type(exc).__name__,
            )
            rolled_back = False
            if backup_path is not None:
                rolled_back = self.rollback(backup_path, config_path)
            elif not file_existed and config_path.exists():
                try:
                    config_path.unlink()
                    rolled_back = True
                except OSError:
                    pass
            rollback_note = " Original file restored." if rolled_back else ""
            err_msg = (
                f"Post-write verification failed ({type(exc).__name__}).{rollback_note}"
            )
            return ConfigOperationResult(
                success=False,
                client_id=adapter.client_id,
                config_path=str(config_path),
                backup_path=str(backup_path) if backup_path else None,
                server_entry_key=server_entry_key,
                status="failed",
                missing_credentials=missing_credentials,
                validation_errors=[err_msg],
                message=err_msg,
            )

        if missing_credentials:
            missing_list = ", ".join(missing_credentials)
            return ConfigOperationResult(
                success=True,
                client_id=adapter.client_id,
                config_path=str(config_path),
                backup_path=str(backup_path) if backup_path else None,
                server_entry_key=server_entry_key,
                status="requires_user_action",
                missing_credentials=missing_credentials,
                message=(
                    f"Configuration written for '{server_entry_key}' without secret values, "
                    f"but required credentials are missing: {missing_list}."
                ),
            )

        return ConfigOperationResult(
            success=True,
            client_id=adapter.client_id,
            config_path=str(config_path),
            backup_path=str(backup_path) if backup_path else None,
            server_entry_key=server_entry_key,
            status="configured",
            missing_credentials=[],
            message=f"Successfully configured '{server_entry_key}' in {adapter.client_id}.",
        )

    def rollback(self, backup_path: Path | str, config_path: Path | str) -> bool:
        """Atomically restore ``backup_path`` to ``config_path`` and verify readability."""
        backup = Path(backup_path)
        target = Path(config_path)
        if not backup.is_file():
            logger.error("Rollback backup file does not exist: %s", backup)
            return False

        try:
            backup_bytes = backup.read_bytes()
            _atomic_write_bytes(target, backup_bytes)
            restored_bytes = target.read_bytes()
            if restored_bytes != backup_bytes:
                logger.error("Rollback verification byte mismatch for %s.", target)
                return False
            parsed = json.loads(restored_bytes.decode("utf-8"))
            if not isinstance(parsed, dict):
                logger.error("Rollback verification failed: restored JSON is not an object.")
                return False
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            logger.error("Rollback failed for %s (%s).", target, type(exc).__name__)
            return False

        logger.info("Successfully rolled back %s from backup %s.", target, backup)
        return True


__all__ = [
    "ConfigManager",
    "ConfigOperationResult",
    "ConfigStatus",
]
