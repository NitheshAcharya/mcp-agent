"""Phase 9 local agent test suite: MCP tool execution, allowlist, schema, redaction, and RPC gating."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any

from local_agent.config_management.credentials import CredentialStore
from local_agent.core.redaction import REDACTED
from local_agent.main import _build_rpc_handler
from local_agent.mcp_client_management.lifecycle import (
    MCPConnectionManager,
    ResolvedServerSpec,
)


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


class _FakeToolCallClientSession:
    """Mocked mcp.ClientSession supporting initialize, list_tools, and call_tool."""

    def __init__(
        self,
        *,
        tools: list[Any] | None = None,
        call_result: Any = None,
        call_exc: BaseException | None = None,
        call_delay: float = 0.0,
    ) -> None:
        self._tools = tools or []
        self._call_result = call_result
        self._call_exc = call_exc
        self._call_delay = call_delay
        self.called: list[tuple[str, dict[str, Any]]] = []

    async def initialize(self) -> Any:
        return SimpleNamespace(
            protocolVersion="2025-03-26",
            serverInfo=SimpleNamespace(name="mock-mcp-server"),
        )

    async def list_tools(self) -> Any:
        return SimpleNamespace(tools=self._tools)

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        if self._call_delay > 0:
            await asyncio.sleep(self._call_delay)
        if self._call_exc is not None:
            raise self._call_exc
        self.called.append((tool_name, arguments))
        return self._call_result


def _make_tool(name: str = "list_issues") -> Any:
    return SimpleNamespace(
        name=name,
        description="List issues in a repository",
        inputSchema={
            "type": "object",
            "properties": {
                "repo": {"type": "string"},
                "limit": {"type": "integer"},
            },
            "required": ["repo"],
        },
    )


def test_call_tool_valid_read_only_returns_sanitized_output() -> None:
    async def _run() -> None:
        session = _FakeToolCallClientSession(
            tools=[_make_tool("list_issues")],
            call_result=SimpleNamespace(
                isError=False,
                content=[SimpleNamespace(text="Issue #1: Fix bug\x00\x07")],
                structuredContent={"count": 1, "items": [{"id": 1}]},
            ),
        )

        @asynccontextmanager
        async def factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield session

        manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=factory,
        )
        res = await manager.call_tool(
            "srv-1",
            "list_issues",
            {"repo": "octocat/hello-world", "limit": 5},
            plan_data=_stdio_plan(),
        )
        assert res["success"] is True
        assert res["is_error"] is False
        assert res["text_output"] == "Issue #1: Fix bug"
        assert res["structured_content"] == {"count": 1, "items": [{"id": 1}]}
        assert session.called == [("list_issues", {"repo": "octocat/hello-world", "limit": 5})]

    asyncio.run(_run())


def test_call_tool_rejects_unregistered_tool() -> None:
    async def _run() -> None:
        session = _FakeToolCallClientSession(tools=[_make_tool("list_issues")])

        @asynccontextmanager
        async def factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield session

        manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=factory,
        )
        res = await manager.call_tool(
            "srv-1",
            "drop_database",
            {"repo": "octocat/hello-world"},
            plan_data=_stdio_plan(),
        )
        assert res["success"] is False
        assert res["is_error"] is True
        assert "not registered" in res["error_message"]
        assert session.called == []

    asyncio.run(_run())


def test_call_tool_rejects_invalid_arguments_against_schema() -> None:
    async def _run() -> None:
        session = _FakeToolCallClientSession(tools=[_make_tool("list_issues")])

        @asynccontextmanager
        async def factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield session

        manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=factory,
        )
        # Missing required 'repo'
        res_missing = await manager.call_tool(
            "srv-1",
            "list_issues",
            {"limit": 10},
            plan_data=_stdio_plan(),
        )
        assert res_missing["success"] is False
        assert res_missing["is_error"] is True
        assert "Missing required argument" in res_missing["error_message"]

        # Wrong type for 'limit'
        res_type = await manager.call_tool(
            "srv-1",
            "list_issues",
            {"repo": "octocat/hello-world", "limit": "ten"},
            plan_data=_stdio_plan(),
        )
        assert res_type["success"] is False
        assert res_type["is_error"] is True
        assert "must be of type integer" in res_type["error_message"]
        assert session.called == []

    asyncio.run(_run())


def test_call_tool_is_error_true_propagates_failure() -> None:
    async def _run() -> None:
        session = _FakeToolCallClientSession(
            tools=[_make_tool("list_issues")],
            call_result=SimpleNamespace(
                isError=True,
                content=[SimpleNamespace(text="Repository not found")],
                structuredContent={},
            ),
        )

        @asynccontextmanager
        async def factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield session

        manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=factory,
        )
        res = await manager.call_tool(
            "srv-1",
            "list_issues",
            {"repo": "missing/repo"},
            plan_data=_stdio_plan(),
        )
        assert res["success"] is False
        assert res["is_error"] is True
        assert res["error_message"] == "Repository not found"

    asyncio.run(_run())


def test_call_tool_timeout_and_connection_failure_handled_cleanly() -> None:
    async def _run() -> None:
        slow_session = _FakeToolCallClientSession(
            tools=[_make_tool("list_issues")],
            call_delay=0.5,
        )

        @asynccontextmanager
        async def slow_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield slow_session

        manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=slow_factory,
        )
        res_timeout = await manager.call_tool(
            "srv-1",
            "list_issues",
            {"repo": "octocat/hello-world"},
            plan_data=_stdio_plan(),
            timeout=0.05,
        )
        assert res_timeout["success"] is False
        assert res_timeout["is_error"] is True
        assert res_timeout["error_message"]

        @asynccontextmanager
        async def broken_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            raise ConnectionRefusedError("Connection refused")
            yield  # pragma: no cover

        broken_manager = MCPConnectionManager(
            credential_store=_FakeMemoryCredentialStore(),
            session_factory=broken_factory,
        )
        res_conn = await broken_manager.call_tool(
            "srv-2",
            "list_issues",
            {"repo": "octocat/hello-world"},
            plan_data=_stdio_plan(),
        )
        assert res_conn["success"] is False
        assert res_conn["is_error"] is True
        assert "Connection refused" in res_conn["error_message"]

    asyncio.run(_run())


def test_call_tool_redacts_secrets_from_outputs_and_errors() -> None:
    async def _run() -> None:
        injected_secret = "ghp_MySuperSecretCredential123456"
        store = _FakeMemoryCredentialStore({("srv-1", "GITHUB_TOKEN"): injected_secret})
        session = _FakeToolCallClientSession(
            tools=[_make_tool("list_issues")],
            call_result=SimpleNamespace(
                isError=False,
                content=[SimpleNamespace(text=f"Leaked {injected_secret} and sk-abc1234567890")],
                structuredContent={"token": injected_secret, "api_key": "sk-xyz9876543210"},
            ),
        )

        @asynccontextmanager
        async def factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield session

        manager = MCPConnectionManager(credential_store=store, session_factory=factory)
        res = await manager.call_tool(
            "srv-1",
            "list_issues",
            {"repo": "octocat/hello-world"},
            plan_data=_stdio_plan(),
        )
        assert res["success"] is True
        assert injected_secret not in res["text_output"]
        assert "sk-abc1234567890" not in res["text_output"]
        assert REDACTED in res["text_output"]
        assert res["structured_content"]["token"] == REDACTED
        assert res["structured_content"]["api_key"] == REDACTED

        err_session = _FakeToolCallClientSession(
            tools=[_make_tool("list_issues")],
            call_exc=RuntimeError(f"Auth failed with {injected_secret}"),
        )

        @asynccontextmanager
        async def err_factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield err_session

        err_manager = MCPConnectionManager(credential_store=store, session_factory=err_factory)
        err_res = await err_manager.call_tool(
            "srv-1",
            "list_issues",
            {"repo": "octocat/hello-world"},
            plan_data=_stdio_plan(),
        )
        assert err_res["success"] is False
        assert injected_secret not in err_res["error_message"]
        assert REDACTED in err_res["error_message"]

    asyncio.run(_run())


def test_rpc_handler_rejects_unverified_approval() -> None:
    async def _run() -> None:
        session = _FakeToolCallClientSession(tools=[_make_tool("list_issues")])

        @asynccontextmanager
        async def factory(_spec: ResolvedServerSpec, _timeout: float) -> AsyncIterator[Any]:
            yield session

        store = _FakeMemoryCredentialStore()
        manager = MCPConnectionManager(credential_store=store, session_factory=factory)
        rpc_handler = _build_rpc_handler(manager, store)

        res_false = await rpc_handler(
            "mcp_call_tool",
            {
                "request_id": "req-1",
                "server_id": "srv-1",
                "tool_name": "list_issues",
                "arguments": {"repo": "octocat/hello-world"},
                "approval_verified": False,
                "plan_data": _stdio_plan(),
            },
        )
        assert res_false is not None
        assert res_false["success"] is False
        assert res_false["is_error"] is True
        assert "approval_verified must be True" in res_false["error_message"]
        assert session.called == []

    asyncio.run(_run())
