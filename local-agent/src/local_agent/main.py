"""Local agent entrypoint (strictly outbound WebSocket companion)."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import logging
import shutil
import signal
import sys
from typing import Any

import httpx

from local_agent.communication.ws_client import AgentWebSocketClient, JobHandler, RpcHandler
from local_agent.config_management.credentials import (
    CredentialStore,
    CredentialStoreError,
    get_missing_secret_names,
)
from local_agent.core.config import Settings, settings
from local_agent.core.redaction import redact_secrets
from local_agent.mcp_client_management.lifecycle import MCPConnectionManager
from local_agent.mcp_client_management.monitor import MCPConnectionMonitor

logger = logging.getLogger(__name__)


def _check_keyring_available() -> bool:
    """Safely check whether the keyring package is importable."""
    return importlib.util.find_spec("keyring") is not None


def collect_capabilities(agent_settings: Settings = settings) -> dict[str, Any]:
    """Detect local runtime tools and supported MCP clients."""
    python_path = shutil.which("python") or shutil.which("python3")
    return {
        "runtimes": {
            "node": shutil.which("node") is not None,
            "npm": shutil.which("npm") is not None,
            "npx": shutil.which("npx") is not None,
            "uv": shutil.which("uv") is not None,
            "python": python_path is not None,
            "docker": shutil.which("docker") is not None,
        },
        "keyring_available": _check_keyring_available(),
        "supported_clients": ["claude_desktop", "cursor", "vscode"],
        "default_target_client": agent_settings.default_target_client,
        "policy": {
            "allow_npm_install": agent_settings.allow_npm_install,
            "allow_pypi_install": agent_settings.allow_pypi_install,
            "allow_docker_pull": agent_settings.allow_docker_pull,
            "allowed_npm_scopes": agent_settings.allowed_npm_scopes_list,
        },
    }


def _build_job_handler(agent_settings: Settings) -> JobHandler:
    """Lazily wire setup_execution.runner.JobExecutor when available."""
    try:
        from local_agent.setup_execution.runner import JobExecutor
    except ImportError:
        logger.warning(
            "setup_execution.runner.JobExecutor is not installed yet; "
            "incoming approved jobs will report unavailable."
        )

        async def _unavailable_handler(
            job_payload: dict[str, Any],
            report_update: Any,
            is_cancelled: Any,
        ) -> dict[str, Any]:
            _ = (job_payload, report_update, is_cancelled)
            return {
                "status": "failed",
                "message": "Job executor module is not available in this local agent build.",
                "error": "local_agent.setup_execution.runner.JobExecutor is missing.",
            }

        return _unavailable_handler

    from local_agent.config_management.manager import ConfigManager
    from local_agent.core.redaction import redact_secrets
    from local_agent.setup_execution.registry import get_adapter

    allowed_scopes = set(agent_settings.allowed_npm_scopes_list) or None

    def _adapter_factory(method: str) -> Any:
        return get_adapter(
            method,
            allow_npm=agent_settings.allow_npm_install,
            allow_pypi=agent_settings.allow_pypi_install,
            allow_docker=agent_settings.allow_docker_pull,
            allowed_npm_scopes=allowed_scopes,
            redactor=redact_secrets,
        )

    config_manager = ConfigManager(backup_dir=agent_settings.resolved_config_backup_dir)
    executor = JobExecutor(
        install_base_dir=agent_settings.resolved_install_base_dir,
        config_manager=config_manager,
        adapter_factory=_adapter_factory,
        redactor=redact_secrets,
        execution_timeout=agent_settings.execution_timeout_seconds,
    )

    async def _execute_with_runner(
        job_payload: dict[str, Any],
        report_update: Any,
        is_cancelled: Any,
    ) -> dict[str, Any] | None:
        return await executor.execute(
            job_payload,
            report_update=report_update,
            is_cancelled=is_cancelled,
        )

    return _execute_with_runner


def _install_signal_handlers(loop: asyncio.AbstractEventLoop, client: AgentWebSocketClient) -> None:
    """Install SIGINT/SIGTERM handlers that trigger graceful client shutdown."""

    def _request_stop() -> None:
        logger.info("Shutdown signal received; stopping local agent gracefully...")
        client.request_stop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _request_stop)
        except (NotImplementedError, RuntimeError):
            signal.signal(sig, lambda _signum, _frame: loop.call_soon_threadsafe(_request_stop))


def _configure_logging(log_level: str) -> None:
    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


def _build_rpc_handler(
    connection_manager: MCPConnectionManager,
    credential_store: CredentialStore,
) -> RpcHandler:
    """Build the Phase 8 RPC dispatcher for MCP health, reconnect, credentials, and tools."""

    async def _handle_rpc(msg_type: str, message: dict[str, Any]) -> dict[str, Any] | None:
        request_id = message.get("request_id")
        server_id = str(message.get("server_id") or "")
        installation_id = message.get("installation_id")
        plan_data = message.get("plan_data") if isinstance(message.get("plan_data"), dict) else None
        user_config = (
            message.get("user_config") if isinstance(message.get("user_config"), dict) else None
        )
        server_meta = (
            message.get("server_meta")
            if isinstance(message.get("server_meta"), dict)
            else (
                message.get("install_metadata")
                if isinstance(message.get("install_metadata"), dict)
                else None
            )
        )
        if server_meta is None and any(
            k in message for k in ("package_name", "runtime", "transport")
        ):
            server_meta = {
                "package_name": message.get("package_name") or "",
                "runtime": message.get("runtime") or "",
                "transport": message.get("transport") or "",
                "install_metadata": (
                    message.get("install_metadata")
                    if isinstance(message.get("install_metadata"), dict)
                    else {}
                ),
            }
        target_client = message.get("target_client")

        if msg_type == "mcp_health_check":
            result = await connection_manager.check_health(
                server_id,
                installation_id=installation_id,
                plan_data=plan_data,
                user_config=user_config,
                server_meta=server_meta,
                target_client=target_client,
                timeout=message.get("timeout"),
            )
            return {"type": "mcp_health_result", "request_id": request_id, **result}

        if msg_type == "mcp_reconnect":
            result = await connection_manager.reconnect(
                server_id,
                installation_id=installation_id,
                plan_data=plan_data,
                user_config=user_config,
                server_meta=server_meta,
                target_client=target_client,
                timeout=message.get("timeout"),
            )
            return {"type": "mcp_health_result", "request_id": request_id, **result}

        if msg_type == "mcp_discover_tools":
            result = await connection_manager.discover_tools(
                server_id,
                installation_id=installation_id,
                plan_data=plan_data,
                user_config=user_config,
                server_meta=server_meta,
                target_client=target_client,
                timeout=message.get("timeout"),
            )
            return {"type": "mcp_tools_result", "request_id": request_id, **result}

        if msg_type == "mcp_call_tool":
            tool_name = message.get("tool_name")
            if not isinstance(tool_name, str) or not tool_name.strip():
                return {
                    "type": "mcp_tool_call_result",
                    "request_id": request_id,
                    "server_id": server_id,
                    "tool_name": "",
                    "success": False,
                    "is_error": True,
                    "text_output": "",
                    "structured_content": {},
                    "latency_ms": 0.0,
                    "error_message": "tool_name must be a non-empty string.",
                }
            if message.get("approval_verified") is not True:
                return {
                    "type": "mcp_tool_call_result",
                    "request_id": request_id,
                    "server_id": server_id,
                    "tool_name": tool_name.strip(),
                    "success": False,
                    "is_error": True,
                    "text_output": "",
                    "structured_content": {},
                    "latency_ms": 0.0,
                    "error_message": "Tool execution rejected: approval_verified must be True.",
                }
            raw_timeout = message.get("timeout")
            effective_timeout = float(raw_timeout) if raw_timeout is not None else 30.0
            result = await connection_manager.call_tool(
                server_id,
                tool_name.strip(),
                message.get("arguments"),
                installation_id=installation_id,
                plan_data=plan_data,
                user_config=user_config,
                server_meta=server_meta,
                target_client=target_client,
                timeout=effective_timeout,
            )
            return {"type": "mcp_tool_call_result", "request_id": request_id, **result}

        if msg_type == "mcp_credential_set":
            server_key = str(message.get("server_key") or server_id)
            env_var_name = str(message.get("env_var_name") or "")
            secret_value = message.get("value")
            if not isinstance(secret_value, str) or not secret_value.strip():
                return {
                    "type": "mcp_credential_result",
                    "request_id": request_id,
                    "server_id": server_id,
                    "env_var_name": env_var_name,
                    "success": False,
                    "error_message": "Secret value must be a non-empty string.",
                }
            try:
                credential_store.set_secret(server_key, env_var_name, secret_value)
                return {
                    "type": "mcp_credential_result",
                    "request_id": request_id,
                    "server_id": server_id,
                    "env_var_name": env_var_name,
                    "success": True,
                    "backend": credential_store.backend_name(),
                    "error_message": None,
                }
            except (CredentialStoreError, ValueError, TypeError) as exc:
                return {
                    "type": "mcp_credential_result",
                    "request_id": request_id,
                    "server_id": server_id,
                    "env_var_name": env_var_name,
                    "success": False,
                    "backend": credential_store.backend_name(),
                    "error_message": redact_secrets(str(exc), extra_secrets=[secret_value]),
                }

        if msg_type == "mcp_credential_check":
            server_key = str(message.get("server_key") or server_id)
            raw_reqs = (
                message.get("requirements")
                or message.get("env_var_names")
                or message.get("env_vars")
            )
            env_vars = raw_reqs if isinstance(raw_reqs, list) else []
            statuses = credential_store.check_required_env_vars(server_key, env_vars)
            missing = get_missing_secret_names(statuses)
            serialized = [
                {
                    "name": s.name,
                    "present": s.present,
                    "backend": s.backend,
                    "required": s.required,
                }
                for s in statuses
            ]
            return {
                "type": "mcp_credential_result",
                "request_id": request_id,
                "server_id": server_id,
                "success": True,
                "keyring_available": credential_store.is_available(),
                "backend": credential_store.backend_name(),
                "statuses": serialized,
                "requirements": serialized,
                "missing": missing,
                "error_message": None,
            }

        return None

    return _handle_rpc


async def _run_agent(agent_settings: Settings) -> None:
    credential_store = CredentialStore()
    connection_manager = MCPConnectionManager(
        credential_store=credential_store,
        connect_timeout_seconds=agent_settings.mcp_connect_timeout_seconds,
    )
    job_handler = _build_job_handler(agent_settings)
    rpc_handler = _build_rpc_handler(connection_manager, credential_store)
    client = AgentWebSocketClient(
        settings=agent_settings,
        job_handler=job_handler,
        capabilities_provider=lambda: collect_capabilities(agent_settings),
        rpc_handler=rpc_handler,
    )
    monitor = MCPConnectionMonitor(
        connection_manager=connection_manager,
        emit_event=client.emit_event,
        interval_seconds=agent_settings.mcp_health_check_interval_seconds,
    )
    loop = asyncio.get_running_loop()
    _install_signal_handlers(loop, client)
    logger.info("Starting local agent: %s", agent_settings)
    monitor.start()
    try:
        await client.run()
    finally:
        await monitor.stop()


def _exchange_pairing_code(api_url: str, pair_code: str) -> str:
    """Exchange a one-time pairing code for a per-device agent token."""
    endpoint = f"{api_url.rstrip('/')}/agents/pair"
    resp = httpx.post(endpoint, json={"code": pair_code.strip()}, timeout=15.0)
    resp.raise_for_status()
    data = resp.json()
    token = str(data.get("agent_token") or "").strip()
    if not token:
        raise ValueError("Backend did not return an agent_token.")
    return token


def main(argv: list[str] | None = None) -> None:
    """Entrypoint for the Universal MCP Agent local companion."""
    parser = argparse.ArgumentParser(description="Universal MCP Local Companion Agent")
    parser.add_argument("--pair", dest="pair_code", help="One-time pairing code from the dashboard")
    parser.add_argument("--url", dest="backend_url", help="Backend API base URL (ending in /api/v1)")
    args, _ = parser.parse_known_args(argv)

    _configure_logging(settings.log_level)

    updates: dict[str, Any] = {}
    if args.backend_url:
        updates["backend_api_url"] = args.backend_url.strip().rstrip("/")

    target_api_url = str(updates.get("backend_api_url") or settings.backend_api_url)
    store = CredentialStore()

    if args.pair_code:
        try:
            paired_token = _exchange_pairing_code(target_api_url, args.pair_code)
            updates["local_agent_token"] = paired_token
            if store.is_available():
                try:
                    store.set_secret("local-agent", "PAIRED_AGENT_TOKEN", paired_token)
                except CredentialStoreError:
                    pass
            logger.info("Successfully paired Local Agent with %s.", target_api_url)
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to pair Local Agent with code %r: %s", args.pair_code, exc)
            sys.exit(1)
    elif not settings.is_agent_token_configured and store.is_available():
        stored_token = store.get_secret("local-agent", "PAIRED_AGENT_TOKEN")
        if stored_token:
            updates["local_agent_token"] = stored_token

    runtime_settings = settings.model_copy(update=updates) if updates else settings

    if not runtime_settings.is_agent_token_configured:
        logger.error(
            "Refusing to start: no LOCAL_AGENT_TOKEN or paired device token found. "
            "Click 'Generate Pairing Command' on the dashboard and run with --pair PAIR-XXXXXX."
        )
        sys.exit(1)

    try:
        asyncio.run(_run_agent(runtime_settings))
    except KeyboardInterrupt:
        logger.info("Local agent interrupted; exiting.")


if __name__ == "__main__":
    main()
