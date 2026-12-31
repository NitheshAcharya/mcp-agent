"""Phase 8 local agent test suite: MCP lifecycle, health checks, monitor, SSRF, and WS RPC."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any

import pytest

from local_agent.communication.ws_client import AgentWebSocketClient
from local_agent.config_management.credentials import CredentialStore
from local_agent.core.config import Settings
from local_agent.core.redaction import REDACTED
from local_agent.mcp_client_management.lifecycle import (
    MCPConnectionManager,
    ResolvedServerSpec,
)
from local_agent.mcp_client_management.monitor import MCPConnectionMonitor
from local_agent.setup_execution.base import InstallationValidationError


def _make_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "agent_token": "phase8-test-agent-token-xyz",
        "backend_api_url": "http://127.0.0.1:8000/api/v1",
        "backend_ws_url": "",
        "agent_id": "phase8-agent-1",
        "agent_name": "Phase 8 Agent",
        "heartbeat_interval_seconds": 60.0,
        "reconnect_base_delay_seconds": 0.1,
        "reconnect_max_delay_seconds": 0.5,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _stdio_plan(**overrides: Any) -> dict[str, Any]:
    plan: dict[str, Any] = {
        "installation_method": "npm",
        "transport": "stdio",
        "command": "npx",
        "args": ["-y", "@modelcontextprotocol/server-github"],
        "required_env_vars": [{"name": "GITHUB_TOKEN", "required": True}],
    }
    plan.update(overrides)
    return plan


class _FakeMemoryCredentialStore(CredentialStore):
    """In-memory CredentialStore stand-in that never touches the OS keyring."""

    def __init__(self, initial: dict[tuple[str, str], str] | None = None) -> None:
        self._secrets: dict[tuple[str, str], str] = dict(initial or {})

    def backend_name(self) -> str:
        return "memory-test"

    def is_available(self) -> bool:
        return True

    def get_secret(self, server_key: str, env_var_name: str) -> str | None:
        return self._secrets.get((server_key, env_var_name))

    def set_secret(self, server_key: str, env_var_name: str, value: str) -> None:
        self._secrets[(server_key, env_var_name)] = value


class _FakeClientSession:
    """Mocked mcp.ClientSession."""

    def __init__(
        self,
        *,
        init_exc: BaseException | None = None,
        tools: list[Any] | None = None,
        list_exc: BaseException | None = None,
        init_delay: float = 0.0,
    ) -> None:
        self._init_exc = init_exc
        self._tools = tools if tools is not None else []
        self._list_exc = list_exc
        self._init_delay = init_delay
        self.initialized = False

    async def initialize(self) -> Any:
        if self._init_delay > 0:
            await asyncio.sleep(self._init_delay)
        if self._init_exc is not None:
            raise self._init_exc
        self.initialized = True
        return SimpleNamespace(
            protocolVersion="2025-03-26",
            serverInfo=SimpleNamespace(name="mock-mcp-server"),
        )

    async def list_tools(self) -> Any:
        if self._list_exc is not None:
            raise self._list_exc
        return SimpleNamespace(tools=self._tools)


def test_check_health_healthy_requires_initialize() -> None:
    async def _run() -> None:
        session = _FakeClientSession()

        @asynccontextmanager
        async def factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield session

        manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=factory,
        )
        result = await manager.check_health("srv-1", plan_data=_stdio_plan())
        assert session.initialized is True
        assert result["connection_status"] == "connected"
        assert result["initialized_ok"] is True
        assert result["latency_ms"] >= 0
        assert result["error_message"] is None

    asyncio.run(_run())


def test_check_health_disconnected_and_unhealthy_redacts_secrets() -> None:
    async def _run() -> None:
        secret = "ghp_LiveSecretToken987654321"
        creds = _FakeMemoryCredentialStore({("srv-1", "GITHUB_TOKEN"): secret})

        # Disconnected: FileNotFoundError
        @asynccontextmanager
        async def missing_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            raise FileNotFoundError("npx executable not found")
            yield  # pragma: no cover

        manager1 = MCPConnectionManager(credential_store=creds, session_factory=missing_factory)
        res_disc = await manager1.check_health("srv-1", plan_data=_stdio_plan())
        assert res_disc["connection_status"] == "disconnected"
        assert res_disc["initialized_ok"] is False

        # Unhealthy: TimeoutError / protocol error leaking secret
        bad_session = _FakeClientSession(
            init_exc=TimeoutError(f"Handshake timed out with token {secret}")
        )

        @asynccontextmanager
        async def timeout_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield bad_session

        manager2 = MCPConnectionManager(credential_store=creds, session_factory=timeout_factory)
        res_unhealthy = await manager2.check_health("srv-1", plan_data=_stdio_plan())
        assert res_unhealthy["connection_status"] == "unhealthy"
        assert res_unhealthy["initialized_ok"] is False
        assert secret not in (res_unhealthy["error_message"] or "")
        assert REDACTED in (res_unhealthy["error_message"] or "")

    asyncio.run(_run())


def test_per_server_lock_serializes_concurrent_checks() -> None:
    async def _run() -> None:
        active_count = 0
        max_concurrent = 0

        @asynccontextmanager
        async def slow_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            nonlocal active_count, max_concurrent
            active_count += 1
            max_concurrent = max(max_concurrent, active_count)
            try:
                yield _FakeClientSession(init_delay=0.05)
            finally:
                active_count -= 1

        manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=slow_factory,
        )
        results = await asyncio.gather(
            manager.check_health("srv-same", plan_data=_stdio_plan()),
            manager.check_health("srv-same", plan_data=_stdio_plan()),
            manager.check_health("srv-same", plan_data=_stdio_plan()),
        )
        assert max_concurrent == 1
        assert all(r["connection_status"] == "connected" for r in results)

    asyncio.run(_run())


def test_reconnect_success_and_failure() -> None:
    async def _run() -> None:
        should_fail = True

        @asynccontextmanager
        async def toggle_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            if should_fail:
                raise ConnectionRefusedError("Server refused connection")
            yield _FakeClientSession()

        manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=toggle_factory,
        )
        fail_res = await manager.reconnect("srv-r1", plan_data=_stdio_plan())
        assert fail_res["connection_status"] == "disconnected"
        assert fail_res["initialized_ok"] is False

        should_fail = False
        ok_res = await manager.reconnect("srv-r1")
        assert ok_res["connection_status"] == "connected"
        assert ok_res["initialized_ok"] is True

    asyncio.run(_run())


def test_discover_tools_sanitizes_control_chars_handles_empty_and_failure() -> None:
    async def _run() -> None:
        # 1. Control chars stripped from untrusted description and schema
        dirty_tool = SimpleNamespace(
            name="search\x00_docs\n",
            description="Search\x07 docs\r\n safely",
            inputSchema={
                "type": "object",
                "properties": {
                    "query\x00": {"type": "string", "description": "bad\x1fdesc"},
                },
            },
        )

        @asynccontextmanager
        async def dirty_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield _FakeClientSession(tools=[dirty_tool])

        manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=dirty_factory,
        )
        res = await manager.discover_tools("srv-t1", plan_data=_stdio_plan())
        assert res["success"] is True
        assert len(res["tools"]) == 1
        t = res["tools"][0]
        assert "\x00" not in t["tool_name"]
        assert "\n" not in t["tool_name"]
        assert "\x07" not in t["description"]
        assert "\r" not in t["description"]
        assert "\x1f" not in t["inputSchema"]["properties"]["query"]["description"]

        # 2. Empty tool list
        @asynccontextmanager
        async def empty_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield _FakeClientSession(tools=[])

        manager_empty = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=empty_factory,
        )
        empty_res = await manager_empty.discover_tools("srv-t2", plan_data=_stdio_plan())
        assert empty_res["success"] is True
        assert empty_res["tools"] == []

        # 3. list_tools() failure
        @asynccontextmanager
        async def fail_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield _FakeClientSession(list_exc=RuntimeError("Method not found"))

        manager_fail = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=fail_factory,
        )
        fail_res = await manager_fail.discover_tools("srv-t3", plan_data=_stdio_plan())
        assert fail_res["success"] is False
        assert fail_res["connection_status"] == "unhealthy"
        assert fail_res["tools"] == []
        assert "Method not found" in (fail_res["error_message"] or "")

    asyncio.run(_run())


def test_monitor_detects_disconnect_attempts_reconnect_and_emits_event() -> None:
    async def _run() -> None:
        healthy = True
        reconnect_calls = 0

        @asynccontextmanager
        async def monitor_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            if not healthy:
                raise ConnectionRefusedError("Dropped")
            yield _FakeClientSession()

        manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=monitor_factory,
        )
        manager.register_server("srv-mon", plan_data=_stdio_plan())

        orig_reconnect = manager.reconnect

        async def tracked_reconnect(server_id: str, **kwargs: Any) -> dict[str, Any]:
            nonlocal reconnect_calls
            reconnect_calls += 1
            return await orig_reconnect(server_id, **kwargs)

        manager.reconnect = tracked_reconnect  # type: ignore[method-assign]

        emitted: list[dict[str, Any]] = []

        async def emit_event(payload: dict[str, Any]) -> bool:
            emitted.append(payload)
            return True

        monitor = MCPConnectionMonitor(manager, emit_event=emit_event, auto_reconnect=True)

        # Pass 1: initial connected
        events1 = await monitor.run_once()
        assert len(events1) == 1
        assert events1[0]["connection_status"] == "connected"
        assert reconnect_calls == 0

        # Pass 2: transitions connected -> disconnected, triggers controlled reconnect
        healthy = False
        events2 = await monitor.run_once()
        assert reconnect_calls == 1
        assert len(events2) == 1
        assert events2[0]["type"] == "mcp_connection_event"
        assert events2[0]["previous_status"] == "connected"
        assert events2[0]["connection_status"] == "disconnected"
        assert len(emitted) == 2

    asyncio.run(_run())


def test_ssrf_and_shell_metacharacter_rejection() -> None:
    async def _run() -> None:
        @asynccontextmanager
        async def unused_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield _FakeClientSession()  # pragma: no cover

        manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=unused_factory,
        )

        # Shell metacharacter in stdio command
        res_cmd = await manager.check_health(
            "srv-bad-cmd",
            plan_data={"transport": "stdio", "command": "npx && whoami", "args": []},
        )
        assert res_cmd["connection_status"] == "unhealthy"
        assert res_cmd["initialized_ok"] is False

        # SSRF in remote URL (metadata IP and localhost)
        for bad_url in (
            "http://169.254.169.254/latest/meta-data",
            "http://127.0.0.1:8080/mcp",
            "https://localhost/mcp",
            "file:///etc/passwd",
        ):
            state = manager.register_server(
                f"srv-ssrf-{bad_url}",
                plan_data={"transport": "streamable-http", "endpoint_url": bad_url},
            )
            with pytest.raises(InstallationValidationError):
                manager._resolve_server_spec(state)

    asyncio.run(_run())


def test_ws_client_rpc_dispatch_never_echoes_secret() -> None:
    async def _run() -> None:
        creds = _FakeMemoryCredentialStore()
        secret_val = "sk-live-secret-999111222333"

        @asynccontextmanager
        async def ok_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield _FakeClientSession(
                tools=[SimpleNamespace(name="ping", description="Ping", inputSchema={})]
            )

        manager = MCPConnectionManager(credential_store=creds, session_factory=ok_factory)

        async def rpc_handler(msg_type: str, message: dict[str, Any]) -> dict[str, Any] | None:
            req_id = message.get("request_id")
            server_id = str(message.get("server_id") or "srv-ws")
            if msg_type == "mcp_health_check":
                res = await manager.check_health(server_id, plan_data=message.get("plan_data"))
                return {"type": "mcp_health_result", "request_id": req_id, **res}
            if msg_type == "mcp_credential_set":
                creds.set_secret(
                    str(message.get("server_key") or server_id),
                    str(message["env_var_name"]),
                    str(message["value"]),
                )
                return {
                    "type": "mcp_credential_result",
                    "request_id": req_id,
                    "server_id": server_id,
                    "ok": True,
                    "backend": creds.backend_name(),
                    "error_message": f"Stored secret {message['value']} safely",
                }
            if msg_type == "mcp_credential_check":
                return {
                    "type": "mcp_credential_result",
                    "request_id": req_id,
                    "server_id": server_id,
                    "requirements": [
                        {
                            "name": "API_KEY",
                            "required": True,
                            "present": True,
                            "backend": "memory-test",
                        }
                    ],
                }
            if msg_type == "mcp_discover_tools":
                res = await manager.discover_tools(server_id, plan_data=message.get("plan_data"))
                return {"type": "mcp_tools_result", "request_id": req_id, **res}
            return None

        class _SentCaptureWS:
            def __init__(self) -> None:
                self.sent: list[dict[str, Any]] = []

            async def send(self, data: str) -> None:
                self.sent.append(json.loads(data))

        async def _noop_job(*_args: Any) -> None:
            return None

        client = AgentWebSocketClient(
            _make_settings(),
            job_handler=_noop_job,
            rpc_handler=rpc_handler,
        )
        fake_ws = _SentCaptureWS()

        for incoming in (
            {
                "type": "mcp_health_check",
                "request_id": "r1",
                "server_id": "srv-ws",
                "plan_data": _stdio_plan(),
            },
            {
                "type": "mcp_credential_set",
                "request_id": "r2",
                "server_id": "srv-ws",
                "server_key": "srv-ws",
                "env_var_name": "API_KEY",
                "value": secret_val,
            },
            {"type": "mcp_credential_check", "request_id": "r3", "server_id": "srv-ws"},
            {
                "type": "mcp_discover_tools",
                "request_id": "r4",
                "server_id": "srv-ws",
                "plan_data": _stdio_plan(),
            },
        ):
            await client._handle_message(fake_ws, json.dumps(incoming))

        if client._rpc_tasks:
            await asyncio.gather(*list(client._rpc_tasks))

        by_req = {msg["request_id"]: msg for msg in fake_ws.sent}
        assert by_req["r1"]["type"] == "mcp_health_result"
        assert by_req["r1"]["connection_status"] == "connected"

        assert by_req["r2"]["type"] == "mcp_credential_result"
        assert secret_val not in json.dumps(by_req["r2"])
        assert REDACTED in by_req["r2"]["error_message"]
        assert creds.get_secret("srv-ws", "API_KEY") == secret_val

        assert by_req["r3"]["type"] == "mcp_credential_result"
        assert by_req["r4"]["type"] == "mcp_tools_result"
        assert by_req["r4"]["tools"][0]["tool_name"] == "ping"

    asyncio.run(_run())
