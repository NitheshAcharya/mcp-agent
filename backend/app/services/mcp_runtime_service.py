"""Phase 8 runtime service for MCP health checks, credentials, and tool discovery."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import AppError, BadRequestError
from app.models.entities import CONNECTION_STATUSES, Installation, MCPServer, SetupPlan
from app.modules.setup_planning.metadata_researcher import SetupMetadataResearcher
from app.schemas.mcp_health import (
    ConnectionStatus,
    CredentialRequirementStatus,
    McpCredentialsStatusResponse,
    McpCredentialUpdateRequest,
    McpHealthCheckItemRead,
    McpHealthTriggerRequest,
    McpServerHealthResponse,
    McpToolRead,
    McpToolsDiscoverRequest,
    McpToolsListResponse,
)
from app.services import repositories
from app.services.agent_hub import AgentHub, agent_hub
from app.services.execution_service import _strip_secret_keys_for_dispatch, redact_text

logger = logging.getLogger(__name__)


def _server_key(server: MCPServer) -> str:
    return (
        (server.registry_identifier or "").strip()
        or (server.package_name or "").strip()
        or (server.name or "").strip()
        or str(server.id)
    )


def _server_meta_dict(server: MCPServer) -> dict[str, Any]:
    return {
        "name": server.name,
        "package_name": server.package_name,
        "registry_identifier": server.registry_identifier,
        "runtime": server.runtime,
        "transport": server.transport,
        "source_url": server.source_url,
        "repository_url": server.repository_url,
        "documentation_url": server.documentation_url,
        "capabilities": list(server.capabilities or []),
        "install_metadata": dict(server.install_metadata or {}),
    }


def _normalize_connection_status(raw: Any, *, initialized_ok: bool = False) -> ConnectionStatus:
    candidate = str(raw or "").strip().lower()
    if candidate in CONNECTION_STATUSES:
        return candidate  # type: ignore[return-value]
    return "connected" if initialized_ok else "unhealthy"


def _parse_checked_at(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw if raw.tzinfo is not None else raw.replace(tzinfo=UTC)
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = datetime.fromisoformat(raw.strip())
            return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
        except ValueError:
            pass
    return datetime.now(UTC)


def _derive_required_env_vars(
    server: MCPServer,
    setup_plan: SetupPlan | None,
) -> list[dict[str, Any]]:
    """Extract non-secret env var requirements from SetupPlan or SetupMetadataResearcher."""
    raw_items: list[Any] = []
    if setup_plan is not None and isinstance(setup_plan.plan_data, Mapping):
        plan_envs = setup_plan.plan_data.get("required_env_vars")
        if isinstance(plan_envs, list):
            raw_items = plan_envs

    if not raw_items:
        install_meta = server.install_metadata if isinstance(server.install_metadata, Mapping) else {}
        meta_envs = install_meta.get("required_env_vars")
        if isinstance(meta_envs, list):
            raw_items = meta_envs

    if not raw_items:
        researched = SetupMetadataResearcher().research(_server_meta_dict(server))
        raw_items = [item.model_dump() for item in researched.required_env_vars]

    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw_items:
        if isinstance(item, Mapping):
            name = str(item.get("name") or "").strip()
            required = bool(item.get("required", True))
        elif isinstance(item, str):
            name = item.strip()
            required = True
        else:
            continue
        if not name or name in seen:
            continue
        seen.add(name)
        normalized.append({"name": name, "required": required})
    return normalized


def _merge_requirement_statuses(
    declared: list[dict[str, Any]],
    agent_statuses: Any,
    cached: Any,
) -> list[CredentialRequirementStatus]:
    """Merge declared env vars with live agent or cached non-secret presence metadata."""
    by_name: dict[str, dict[str, Any]] = {}

    if isinstance(cached, list):
        for entry in cached:
            if isinstance(entry, Mapping):
                name = str(entry.get("name") or "").strip()
                if name:
                    by_name[name] = {
                        "name": name,
                        "required": bool(entry.get("required", True)),
                        "present": bool(entry.get("present", False)),
                        "backend": str(entry.get("backend") or "keyring").strip() or "keyring",
                    }

    for entry in declared:
        name = entry["name"]
        existing = by_name.get(name, {})
        by_name[name] = {
            "name": name,
            "required": bool(entry.get("required", existing.get("required", True))),
            "present": bool(existing.get("present", False)),
            "backend": str(existing.get("backend") or "keyring"),
        }

    if isinstance(agent_statuses, list):
        for entry in agent_statuses:
            if isinstance(entry, Mapping):
                name = str(entry.get("name") or "").strip()
                if not name:
                    continue
                existing = by_name.get(name, {})
                by_name[name] = {
                    "name": name,
                    "required": bool(entry.get("required", existing.get("required", True))),
                    "present": bool(entry.get("present", False)),
                    "backend": str(
                        entry.get("backend") or existing.get("backend") or "keyring"
                    ).strip()
                    or "keyring",
                }
    elif isinstance(agent_statuses, Mapping):
        for name, present in agent_statuses.items():
            cleaned = str(name).strip()
            if not cleaned:
                continue
            existing = by_name.get(cleaned, {})
            by_name[cleaned] = {
                "name": cleaned,
                "required": bool(existing.get("required", True)),
                "present": bool(present),
                "backend": str(existing.get("backend") or "keyring"),
            }

    return [CredentialRequirementStatus(**item) for item in by_name.values()]


def _build_rpc_server_context(
    server: MCPServer,
    setup_plan: SetupPlan | None,
    *,
    target_client: str,
) -> dict[str, Any]:
    plan_data = (
        _strip_secret_keys_for_dispatch(setup_plan.plan_data or {})
        if setup_plan is not None
        else {}
    )
    user_config = (
        _strip_secret_keys_for_dispatch(setup_plan.user_config or {})
        if setup_plan is not None
        else {}
    )
    return {
        "server_id": str(server.id),
        "server_key": _server_key(server),
        "server_name": server.name,
        "package_name": server.package_name,
        "runtime": server.runtime,
        "transport": server.transport,
        "target_client": (target_client or "vscode").strip() or "vscode",
        "plan_data": plan_data,
        "user_config": user_config,
        "install_metadata": _strip_secret_keys_for_dispatch(server.install_metadata or {}),
    }


def _to_health_response(
    server: MCPServer,
    installation: Installation,
    history: list[Any],
) -> McpServerHealthResponse:
    conn_status: ConnectionStatus = (
        installation.connection_status  # type: ignore[assignment]
        if installation.connection_status in CONNECTION_STATUSES
        else "disconnected"
    )
    return McpServerHealthResponse(
        server_id=server.id,
        installation_id=installation.id,
        installation_status=installation.installation_status,
        connection_status=conn_status,
        health_message=installation.health_message,
        last_health_check_at=installation.last_health_check_at,
        last_healthy_at=installation.last_healthy_at,
        tools_count=installation.tools_count,
        history=[McpHealthCheckItemRead.model_validate(item) for item in history],
    )


class McpRuntimeService:
    """Coordinates live MCP health probes, OS keyring credentials, and tool discovery."""

    def get_health(
        self,
        db: Session,
        server_id: uuid.UUID | str,
        *,
        device_id: str | None = None,
        history_limit: int = 20,
    ) -> McpServerHealthResponse:
        server = repositories.get_mcp_server(db, server_id)
        installation = repositories.get_or_create_installation(
            db, server.id, device_id=device_id
        )
        db.commit()
        history = repositories.list_health_checks_for_installation(
            db, installation.id, limit=history_limit
        )
        return _to_health_response(server, installation, history)

    async def _run_health_rpc(
        self,
        db: Session,
        server_id: uuid.UUID | str,
        payload: McpHealthTriggerRequest,
        *,
        msg_type: str,
        device_id: str | None = None,
        hub: AgentHub | None = None,
    ) -> McpServerHealthResponse:
        server = repositories.get_mcp_server(db, server_id)
        installation = repositories.get_or_create_installation(
            db, server.id, device_id=device_id
        )
        db.commit()

        target_hub = hub or agent_hub
        selected_agent_id = target_hub.select_agent(payload.agent_id)
        if selected_agent_id is None:
            raise AppError(
                "No local agent is currently connected.",
                code="agent_offline",
                status_code=503,
            )

        setup_plan = repositories.get_latest_setup_plan_for_server(
            db, server.id, project_id=payload.project_id
        )
        rpc_payload = _build_rpc_server_context(
            server, setup_plan, target_client=payload.target_client
        )

        response = await target_hub.request_agent(
            selected_agent_id,
            msg_type,
            rpc_payload,
            timeout=25.0,
        )

        initialized_ok = bool(response.get("initialized_ok", False))
        connection_status = _normalize_connection_status(
            response.get("connection_status") or response.get("status"),
            initialized_ok=initialized_ok,
        )
        raw_error = str(response.get("error_message") or response.get("error") or "").strip()
        raw_health_msg = response.get("health_message") or response.get("message")
        transport = str(response.get("transport") or server.transport or "").strip()
        checked_at = _parse_checked_at(response.get("checked_at") or response.get("timestamp"))

        updated_inst, _ = repositories.record_health_check_result(
            db,
            installation_id=installation.id,
            agent_id=selected_agent_id,
            connection_status=connection_status,
            transport=transport,
            latency_ms=response.get("latency_ms"),
            initialized_ok=initialized_ok,
            error_message=redact_text(raw_error),
            health_message=redact_text(str(raw_health_msg))
            if raw_health_msg is not None
            else None,
            checked_at=checked_at,
            project_id=payload.project_id,
            server_name=server.name,
        )
        history = repositories.list_health_checks_for_installation(db, updated_inst.id, limit=20)
        return _to_health_response(server, updated_inst, history)

    async def trigger_health_check(
        self,
        db: Session,
        server_id: uuid.UUID | str,
        payload: McpHealthTriggerRequest,
        *,
        device_id: str | None = None,
        hub: AgentHub | None = None,
    ) -> McpServerHealthResponse:
        return await self._run_health_rpc(
            db,
            server_id,
            payload,
            msg_type="mcp_health_check",
            device_id=device_id,
            hub=hub,
        )

    async def trigger_reconnect(
        self,
        db: Session,
        server_id: uuid.UUID | str,
        payload: McpHealthTriggerRequest,
        *,
        device_id: str | None = None,
        hub: AgentHub | None = None,
    ) -> McpServerHealthResponse:
        return await self._run_health_rpc(
            db,
            server_id,
            payload,
            msg_type="mcp_reconnect",
            device_id=device_id,
            hub=hub,
        )

    async def get_credentials_status(
        self,
        db: Session,
        server_id: uuid.UUID | str,
        *,
        agent_id: str | None = None,
        project_id: uuid.UUID | str | None = None,
        device_id: str | None = None,
        hub: AgentHub | None = None,
    ) -> McpCredentialsStatusResponse:
        server = repositories.get_mcp_server(db, server_id)
        installation = repositories.get_or_create_installation(
            db, server.id, device_id=device_id
        )
        db.commit()

        setup_plan = repositories.get_latest_setup_plan_for_server(
            db, server.id, project_id=project_id
        )
        declared = _derive_required_env_vars(server, setup_plan)
        key = _server_key(server)

        target_hub = hub or agent_hub
        selected_agent_id = target_hub.select_agent(agent_id)
        if selected_agent_id is None:
            reqs = _merge_requirement_statuses(
                declared, None, installation.credential_requirements
            )
            missing = [r.name for r in reqs if r.required and not r.present]
            return McpCredentialsStatusResponse(
                server_id=server.id,
                server_key=key,
                agent_connected=False,
                requirements=reqs,
                missing_credentials=missing,
                message="Local agent is offline; showing cached credential requirements.",
            )

        try:
            response = await target_hub.request_agent(
                selected_agent_id,
                "mcp_credential_check",
                {
                    "server_id": str(server.id),
                    "server_key": key,
                    "env_var_names": [item["name"] for item in declared],
                    "requirements": declared,
                },
                timeout=15.0,
            )
        except AppError as exc:
            reqs = _merge_requirement_statuses(
                declared, None, installation.credential_requirements
            )
            missing = [r.name for r in reqs if r.required and not r.present]
            return McpCredentialsStatusResponse(
                server_id=server.id,
                server_key=key,
                agent_connected=False,
                requirements=reqs,
                missing_credentials=missing,
                message=exc.message,
            )

        agent_reqs = (
            response.get("requirements")
            or response.get("credentials")
            or response.get("statuses")
        )
        reqs = _merge_requirement_statuses(
            declared, agent_reqs, installation.credential_requirements
        )
        repositories.update_installation_credential_requirements(
            db,
            installation.id,
            [r.model_dump() for r in reqs],
        )
        missing = [r.name for r in reqs if r.required and not r.present]
        msg = redact_text(str(response.get("message") or "").strip())
        return McpCredentialsStatusResponse(
            server_id=server.id,
            server_key=key,
            agent_connected=True,
            requirements=reqs,
            missing_credentials=missing,
            message=msg or ("All required credentials are configured." if not missing else "Missing required credentials."),
        )

    async def update_credential(
        self,
        db: Session,
        server_id: uuid.UUID | str,
        payload: McpCredentialUpdateRequest,
        *,
        project_id: uuid.UUID | str | None = None,
        device_id: str | None = None,
        hub: AgentHub | None = None,
    ) -> McpCredentialsStatusResponse:
        """Forward credential directly to Local Agent OS keyring; NEVER log or persist value."""
        server = repositories.get_mcp_server(db, server_id)
        installation = repositories.get_or_create_installation(
            db, server.id, device_id=device_id
        )
        db.commit()

        setup_plan = repositories.get_latest_setup_plan_for_server(
            db, server.id, project_id=project_id
        )
        declared = _derive_required_env_vars(server, setup_plan)
        declared_names = {item["name"] for item in declared}
        env_var_name = payload.env_var_name.strip()
        if not env_var_name:
            raise BadRequestError("env_var_name must not be empty.")
        if declared_names and env_var_name not in declared_names:
            # Allow declared vars or any valid uppercase env var name explicitly provided.
            declared.append({"name": env_var_name, "required": True})

        target_hub = hub or agent_hub
        selected_agent_id = target_hub.select_agent(payload.agent_id)
        if selected_agent_id is None:
            raise AppError(
                "No local agent is currently connected.",
                code="agent_offline",
                status_code=503,
            )

        key = _server_key(server)
        # Forward secret value strictly over authenticated WS to Local Agent OS keyring.
        # NEVER log payload.value or persist it to PostgreSQL or activity_logs.
        response = await target_hub.request_agent(
            selected_agent_id,
            "mcp_credential_set",
            {
                "server_id": str(server.id),
                "server_key": key,
                "env_var_name": env_var_name,
                "value": payload.value,
                "env_var_names": [item["name"] for item in declared],
            },
            timeout=15.0,
        )

        if (
            response.get("ok") is False
            or response.get("success") is False
            or response.get("error")
            or response.get("error_message")
        ):
            err = redact_text(
                str(
                    response.get("error")
                    or response.get("error_message")
                    or response.get("message")
                    or "Credential update failed."
                )
            )
            raise AppError(err, code="credential_update_failed", status_code=502)

        agent_reqs = (
            response.get("requirements")
            or response.get("credentials")
            or response.get("statuses")
        )
        if agent_reqs is None:
            agent_reqs = [
                {
                    "name": env_var_name,
                    "required": True,
                    "present": True,
                    "backend": str(response.get("backend") or "keyring"),
                }
            ]

        reqs = _merge_requirement_statuses(
            declared, agent_reqs, installation.credential_requirements
        )
        repositories.update_installation_credential_requirements(
            db,
            installation.id,
            [r.model_dump() for r in reqs],
        )
        missing = [r.name for r in reqs if r.required and not r.present]
        return McpCredentialsStatusResponse(
            server_id=server.id,
            server_key=key,
            agent_connected=True,
            requirements=reqs,
            missing_credentials=missing,
            message=f"Stored '{env_var_name}' in Local Agent OS keyring.",
        )

    async def discover_tools(
        self,
        db: Session,
        server_id: uuid.UUID | str,
        payload: McpToolsDiscoverRequest,
        *,
        device_id: str | None = None,
        hub: AgentHub | None = None,
    ) -> McpToolsListResponse:
        server = repositories.get_mcp_server(db, server_id)
        installation = repositories.get_or_create_installation(
            db, server.id, device_id=device_id
        )
        db.commit()

        target_hub = hub or agent_hub
        selected_agent_id = target_hub.select_agent(payload.agent_id)
        if selected_agent_id is None:
            raise AppError(
                "No local agent is currently connected.",
                code="agent_offline",
                status_code=503,
            )

        setup_plan = repositories.get_latest_setup_plan_for_server(
            db, server.id, project_id=payload.project_id
        )
        rpc_payload = _build_rpc_server_context(
            server, setup_plan, target_client=payload.target_client
        )
        rpc_payload["refresh"] = bool(payload.refresh)

        try:
            response = await target_hub.request_agent(
                selected_agent_id,
                "mcp_discover_tools",
                rpc_payload,
                timeout=30.0,
            )
        except AppError:
            repositories.mark_server_tools_stale(db, server.id)
            raise

        if (
            response.get("ok") is False
            or response.get("success") is False
            or response.get("error")
            or response.get("error_message")
        ):
            repositories.mark_server_tools_stale(db, server.id)
            err = redact_text(
                str(
                    response.get("error")
                    or response.get("error_message")
                    or response.get("message")
                    or "MCP tool discovery failed."
                )
            )
            raise AppError(err, code="tool_discovery_failed", status_code=502)

        raw_tools = response.get("tools")
        if raw_tools is None:
            raw_tools = []
        if not isinstance(raw_tools, list):
            repositories.mark_server_tools_stale(db, server.id)
            raise AppError(
                "Local agent returned an invalid tools payload.",
                code="tool_discovery_failed",
                status_code=502,
            )

        synced_at = _parse_checked_at(response.get("synced_at") or response.get("timestamp"))
        updated_inst, saved_tools = repositories.replace_server_tools(
            db,
            server_id=server.id,
            installation_id=installation.id,
            tools=raw_tools,
            synced_at=synced_at,
            project_id=payload.project_id,
            server_name=server.name,
        )
        count = updated_inst.tools_count if updated_inst is not None else len(saved_tools)
        last_synced = (
            updated_inst.tools_last_synced_at if updated_inst is not None else synced_at
        )
        return McpToolsListResponse(
            server_id=server.id,
            server_name=server.name,
            tools_count=count,
            tools_last_synced_at=last_synced,
            tools=[McpToolRead.model_validate(tool) for tool in saved_tools],
            message=f"Discovered {count} tool(s).",
        )

    def list_tools(
        self,
        db: Session,
        server_id: uuid.UUID | str,
        *,
        device_id: str | None = None,
    ) -> McpToolsListResponse:
        server = repositories.get_mcp_server(db, server_id)
        installation = repositories.get_or_create_installation(
            db, server.id, device_id=device_id
        )
        db.commit()
        tools = repositories.list_server_tools(db, server.id)
        return McpToolsListResponse(
            server_id=server.id,
            server_name=server.name,
            tools_count=len(tools) if tools else installation.tools_count,
            tools_last_synced_at=installation.tools_last_synced_at,
            tools=[McpToolRead.model_validate(tool) for tool in tools],
            message="",
        )

    def handle_connection_event(
        self,
        db: Session,
        agent_id: str,
        message: Mapping[str, Any],
    ) -> None:
        """Persist periodic ``mcp_connection_event`` pushed by Local Agent monitoring loop."""
        raw_server_id = str(message.get("server_id") or "").strip()
        if not raw_server_id:
            raise BadRequestError("mcp_connection_event is missing server_id.")

        server = repositories.get_mcp_server(db, raw_server_id)
        installation = repositories.get_or_create_installation(
            db,
            server.id,
            device_id=str(message.get("device_id") or "").strip() or None,
        )
        db.commit()

        initialized_ok = bool(message.get("initialized_ok", False))
        connection_status = _normalize_connection_status(
            message.get("connection_status") or message.get("status"),
            initialized_ok=initialized_ok,
        )
        raw_error = str(message.get("error_message") or message.get("error") or "").strip()
        raw_health_msg = message.get("health_message") or message.get("message")
        transport = str(message.get("transport") or server.transport or "").strip()
        checked_at = _parse_checked_at(message.get("checked_at") or message.get("timestamp"))
        raw_project_id = str(message.get("project_id") or "").strip() or None

        repositories.record_health_check_result(
            db,
            installation_id=installation.id,
            agent_id=agent_id,
            connection_status=connection_status,
            transport=transport,
            latency_ms=message.get("latency_ms"),
            initialized_ok=initialized_ok,
            error_message=redact_text(raw_error),
            health_message=redact_text(str(raw_health_msg))
            if raw_health_msg is not None
            else None,
            checked_at=checked_at,
            project_id=raw_project_id,
            server_name=server.name,
        )


mcp_runtime_service = McpRuntimeService()


def get_mcp_runtime_service() -> McpRuntimeService:
    """FastAPI dependency returning the process-wide McpRuntimeService."""
    return mcp_runtime_service
