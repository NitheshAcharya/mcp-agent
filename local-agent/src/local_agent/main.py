"""Local agent entrypoint (strictly outbound WebSocket companion)."""

from __future__ import annotations

import asyncio
import importlib.util
import logging
import shutil
import signal
import sys
from typing import Any

from local_agent.communication.ws_client import AgentWebSocketClient, JobHandler
from local_agent.core.config import Settings, settings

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


async def _run_agent(agent_settings: Settings) -> None:
    job_handler = _build_job_handler(agent_settings)
    client = AgentWebSocketClient(
        settings=agent_settings,
        job_handler=job_handler,
        capabilities_provider=lambda: collect_capabilities(agent_settings),
    )
    loop = asyncio.get_running_loop()
    _install_signal_handlers(loop, client)
    logger.info("Starting local agent: %s", agent_settings)
    await client.run()


def main() -> None:
    """Entrypoint for the Universal MCP Agent local companion."""
    _configure_logging(settings.log_level)

    if not settings.is_agent_token_configured:
        logger.error(
            "Refusing to start: LOCAL_AGENT_TOKEN is not set. "
            "Configure LOCAL_AGENT_TOKEN in root .env or local-agent/.env "
            "so it matches the backend LOCAL_AGENT_TOKEN."
        )
        sys.exit(1)

    try:
        asyncio.run(_run_agent(settings))
    except KeyboardInterrupt:
        logger.info("Local agent interrupted; exiting.")


if __name__ == "__main__":
    main()
