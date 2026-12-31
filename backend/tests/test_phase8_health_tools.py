"""Phase 8 test suite: MCP server health checks, credentials, tool discovery, and SQL audit."""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    ActivityLog,
    Installation,
    LocalAgent,
    MCPHealthCheck,
    MCPServer,
    MCPTool,
    SetupPlan,
)
from app.schemas.mcp_health import McpCredentialUpdateRequest
from app.services.agent_hub import agent_hub
from app.services.execution_service import REDACTED

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATION_0006_PATH = (
    REPO_ROOT / "database" / "supabase" / "migrations" / "0006_mcp_health_tools_credentials.sql"
)
SCHEMA_SQL_PATH = REPO_ROOT / "database" / "supabase" / "schemas" / "schema.sql"

TEST_AGENT_TOKEN = "test-phase8-agent-token-987654321"


@pytest.fixture(autouse=True)
def _clean_agent_hub() -> Any:
    """Ensure the process-wide agent hub has no leftover connections or pending futures."""
    agent_hub._connections.clear()
    agent_hub._pending_requests.clear()
    yield
    agent_hub._connections.clear()
    agent_hub._pending_requests.clear()


def _create_project(client: TestClient, *, name: str = "Phase 8 Project") -> uuid.UUID:
    resp = client.post(
        "/api/v1/projects",
        json={
            "name": name,
            "description": "Phase 8 runtime health & tools test project.",
            "project_type": "web_app",
            "natural_language_prompt": "Monitor MCP server health and tools.",
            "development_goal": "Verify Phase 8 runtime endpoints.",
        },
    )
    assert resp.status_code == 201
    return uuid.UUID(resp.json()["id"])


def _seed_server(
    db_session: Session,
    *,
    name: str = "GitHub",
    package_name: str = "@modelcontextprotocol/server-github",
    runtime: str = "node",
    transport: str = "stdio",
    install_metadata: dict[str, Any] | None = None,
) -> MCPServer:
    server = MCPServer(
        name=name,
        title=name,
        description=f"Test server {name}",
        package_name=package_name,
        registry_identifier=package_name,
        runtime=runtime,
        transport=transport,
        source_url="https://modelcontextprotocol.io",
        category="Development",
        capabilities=["tools"],
        verified_status="verified",
        registry_source="official_mcp_registry",
        install_metadata=install_metadata or {},
    )
    db_session.add(server)
    db_session.commit()
    db_session.refresh(server)
    return server


def _seed_agent(db_session: Session, agent_id: str = "agent-phase8-1") -> LocalAgent:
    agent = LocalAgent(
        id=agent_id,
        name="Phase 8 Test Agent",
        status="online",
        agent_version="0.1.0",
        os_info="Windows 11",
        capabilities={"mcp_runtime": True},
        last_heartbeat_at=datetime.now(UTC),
    )
    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)
    return agent


def _seed_setup_plan(
    db_session: Session,
    *,
    project_id: uuid.UUID,
    server_id: uuid.UUID,
    required_env_vars: list[dict[str, Any]] | None = None,
) -> SetupPlan:
    plan = SetupPlan(
        project_id=project_id,
        server_id=server_id,
        status="approved",
        setup_complexity="low",
        installation_method="npm",
        plan_data={
            "installation_method": "npm",
            "installation_target": "@modelcontextprotocol/server-github",
            "package_name": "@modelcontextprotocol/server-github",
            "required_env_vars": required_env_vars or [],
        },
        user_config={},
        approval_history=[],
        approval_notes="",
        approved_at=datetime.now(UTC),
    )
    db_session.add(plan)
    db_session.commit()
    db_session.refresh(plan)
    return plan


class _RpcFakeWebSocket:
    """Fake WebSocket that auto-resolves AgentHub RPC requests synchronously."""

    def __init__(self, handler: Any) -> None:
        self.sent: list[dict[str, Any]] = []
        self._handler = handler

    async def send_json(self, payload: dict[str, Any]) -> None:
        self.sent.append(payload)
        response = self._handler(payload)
        if response is not None:
            response.setdefault("request_id", payload.get("request_id"))
            agent_hub.resolve_request(response)


def test_health_check_healthy_persists_and_returns_history(
    client: TestClient,
    db_session: Session,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    agent = _seed_agent(db_session)

    fake_ws = _RpcFakeWebSocket(
        lambda req: {
            "type": "mcp_health_result",
            "server_id": req["server_id"],
            "connection_status": "connected",
            "initialized_ok": True,
            "transport": "stdio",
            "latency_ms": 42,
            "error_message": "",
            "health_message": "MCP server initialized and responding.",
        }
    )
    agent_hub._connections[agent.id] = fake_ws  # type: ignore[assignment]

    resp = client.post(
        f"/api/v1/mcp/servers/{server.id}/health-check",
        json={"agent_id": agent.id, "project_id": str(project_id), "target_client": "vscode"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["connection_status"] == "connected"
    assert body["last_healthy_at"] is not None
    assert len(body["history"]) == 1
    assert body["history"][0]["initialized_ok"] is True
    assert body["history"][0]["latency_ms"] == 42

    assert fake_ws.sent[0]["type"] == "mcp_health_check"

    inst = db_session.execute(
        select(Installation).where(Installation.server_id == server.id)
    ).scalar_one()
    assert inst.connection_status == "connected"
    assert inst.last_healthy_at is not None

    checks = list(
        db_session.execute(
            select(MCPHealthCheck).where(MCPHealthCheck.installation_id == inst.id)
        )
        .scalars()
        .all()
    )
    assert len(checks) == 1
    assert checks[0].connection_status == "connected"

    get_resp = client.get(f"/api/v1/mcp/servers/{server.id}/health")
    assert get_resp.status_code == 200
    assert get_resp.json()["connection_status"] == "connected"
    assert len(get_resp.json()["history"]) == 1


def test_health_check_disconnected_and_unhealthy_redacts_secrets(
    client: TestClient,
    db_session: Session,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    agent = _seed_agent(db_session)
    secret_token = "ghp_superSecretPhase8Token1234567890"

    # First: disconnected
    fake_ws_disconnected = _RpcFakeWebSocket(
        lambda req: {
            "type": "mcp_health_result",
            "server_id": req["server_id"],
            "connection_status": "disconnected",
            "initialized_ok": False,
            "transport": "stdio",
            "latency_ms": 5,
            "error_message": f"Process exited with Bearer {secret_token}",
        }
    )
    agent_hub._connections[agent.id] = fake_ws_disconnected  # type: ignore[assignment]

    resp1 = client.post(
        f"/api/v1/mcp/servers/{server.id}/health-check",
        json={"agent_id": agent.id, "project_id": str(project_id)},
    )
    assert resp1.status_code == 200
    body1 = resp1.json()
    assert body1["connection_status"] == "disconnected"
    assert secret_token not in body1["health_message"]
    assert secret_token not in body1["history"][0]["error_message"]
    assert REDACTED in body1["history"][0]["error_message"]

    # Second: unhealthy
    fake_ws_unhealthy = _RpcFakeWebSocket(
        lambda req: {
            "type": "mcp_health_result",
            "server_id": req["server_id"],
            "connection_status": "unhealthy",
            "initialized_ok": False,
            "transport": "stdio",
            "latency_ms": 15000,
            "error_message": f"Initialize timeout; GITHUB_TOKEN={secret_token}",
        }
    )
    agent_hub._connections[agent.id] = fake_ws_unhealthy  # type: ignore[assignment]

    resp2 = client.post(
        f"/api/v1/mcp/servers/{server.id}/health-check",
        json={"agent_id": agent.id, "project_id": str(project_id)},
    )
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert body2["connection_status"] == "unhealthy"
    assert secret_token not in json.dumps(body2)
    assert REDACTED in body2["history"][0]["error_message"]


def test_reconnect_success_and_offline_timeout_failures(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = _seed_server(db_session)

    # 1. No agent connected -> 503 agent_offline
    offline_resp = client.post(f"/api/v1/mcp/servers/{server.id}/reconnect", json={})
    assert offline_resp.status_code == 503
    assert offline_resp.json()["error"]["code"] == "agent_offline"

    # 2. Agent connected, RPC timeout -> 504 agent_timeout
    agent = _seed_agent(db_session)

    class _SilentWS:
        async def send_json(self, _payload: dict[str, Any]) -> None:
            return None

    agent_hub._connections[agent.id] = _SilentWS()  # type: ignore[assignment]

    async def _fast_wait_for(awaitable: Any, timeout: float = 0.0) -> Any:
        # Close coroutine to avoid unawaited coroutine warning, then raise TimeoutError.
        if hasattr(awaitable, "close"):
            awaitable.close()
        raise TimeoutError()

    monkeypatch.setattr(asyncio, "wait_for", _fast_wait_for)
    timeout_resp = client.post(
        f"/api/v1/mcp/servers/{server.id}/reconnect",
        json={"agent_id": agent.id},
    )
    assert timeout_resp.status_code == 504
    assert timeout_resp.json()["error"]["code"] == "agent_timeout"

    # Restore wait_for and test success
    monkeypatch.undo()
    agent_hub._pending_requests.clear()
    fake_ws = _RpcFakeWebSocket(
        lambda req: {
            "type": "mcp_health_result",
            "server_id": req["server_id"],
            "connection_status": "connected",
            "initialized_ok": True,
            "transport": "stdio",
            "latency_ms": 18,
            "error_message": "",
        }
    )
    agent_hub._connections[agent.id] = fake_ws  # type: ignore[assignment]

    ok_resp = client.post(
        f"/api/v1/mcp/servers/{server.id}/reconnect",
        json={"agent_id": agent.id},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["connection_status"] == "connected"
    assert fake_ws.sent[0]["type"] == "mcp_reconnect"


def test_credentials_get_and_put_never_persist_or_echo_secrets(
    client: TestClient,
    db_session: Session,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_setup_plan(
        db_session,
        project_id=project_id,
        server_id=server.id,
        required_env_vars=[
            {"name": "GITHUB_TOKEN", "required": True},
            {"name": "OPTIONAL_HOST", "required": False},
        ],
    )
    agent = _seed_agent(db_session)

    # Verify McpCredentialUpdateRequest repr hides secret value
    secret_val = "ghp_MyUltraSecretValue999888777"
    req_model = McpCredentialUpdateRequest(env_var_name="GITHUB_TOKEN", value=secret_val)
    assert secret_val not in repr(req_model)

    fake_ws = _RpcFakeWebSocket(
        lambda req: (
            {
                "type": "mcp_credential_result",
                "server_id": req["server_id"],
                "requirements": [
                    {"name": "GITHUB_TOKEN", "required": True, "present": False, "backend": "keyring"},
                    {"name": "OPTIONAL_HOST", "required": False, "present": False, "backend": "keyring"},
                ],
            }
            if req["type"] == "mcp_credential_check"
            else {
                "type": "mcp_credential_result",
                "server_id": req["server_id"],
                "ok": True,
                "backend": "keyring",
                "requirements": [
                    {"name": "GITHUB_TOKEN", "required": True, "present": True, "backend": "keyring"},
                    {"name": "OPTIONAL_HOST", "required": False, "present": False, "backend": "keyring"},
                ],
            }
        )
    )
    agent_hub._connections[agent.id] = fake_ws  # type: ignore[assignment]

    get_resp = client.get(
        f"/api/v1/mcp/servers/{server.id}/credentials",
        params={"agent_id": agent.id, "project_id": str(project_id)},
    )
    assert get_resp.status_code == 200
    get_body = get_resp.json()
    assert get_body["agent_connected"] is True
    assert get_body["missing_credentials"] == ["GITHUB_TOKEN"]
    assert all("value" not in r for r in get_body["requirements"])

    put_resp = client.put(
        f"/api/v1/mcp/servers/{server.id}/credentials",
        params={"project_id": str(project_id)},
        json={
            "env_var_name": "GITHUB_TOKEN",
            "value": secret_val,
            "agent_id": agent.id,
        },
    )
    assert put_resp.status_code == 200
    put_body = put_resp.json()
    assert secret_val not in json.dumps(put_body)
    assert put_body["missing_credentials"] == []
    github_req = next(r for r in put_body["requirements"] if r["name"] == "GITHUB_TOKEN")
    assert github_req["present"] is True

    # Confirm secret was forwarded over WS to agent
    ws_set_msg = next(m for m in fake_ws.sent if m["type"] == "mcp_credential_set")
    assert ws_set_msg["env_var_name"] == "GITHUB_TOKEN"
    assert ws_set_msg["value"] == secret_val

    # Confirm secret is NEVER stored in installations or activity_logs
    inst = db_session.execute(
        select(Installation).where(Installation.server_id == server.id)
    ).scalar_one()
    assert secret_val not in json.dumps(inst.credential_requirements)
    assert secret_val not in inst.health_message

    logs = list(db_session.execute(select(ActivityLog)).scalars().all())
    for log_row in logs:
        assert secret_val not in log_row.description
        assert secret_val not in json.dumps(log_row.metadata_)


def test_discover_tools_persists_empty_and_marks_stale_on_failure(
    client: TestClient,
    db_session: Session,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    agent = _seed_agent(db_session)

    # 1. Successful discovery with 2 tools
    fake_ws = _RpcFakeWebSocket(
        lambda req: {
            "type": "mcp_tools_result",
            "server_id": req["server_id"],
            "tools": [
                {
                    "name": "list_repos",
                    "description": "List GitHub repositories",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"org": {"type": "string"}},
                    },
                },
                {
                    "name": "get_issue",
                    "description": "Fetch issue details",
                    "inputSchema": {"type": "object", "properties": {}},
                },
            ],
        }
    )
    agent_hub._connections[agent.id] = fake_ws  # type: ignore[assignment]

    disc_resp = client.post(
        f"/api/v1/mcp/servers/{server.id}/tools/discover",
        json={"agent_id": agent.id, "project_id": str(project_id)},
    )
    assert disc_resp.status_code == 200
    disc_body = disc_resp.json()
    assert disc_body["tools_count"] == 2
    assert sorted(t["tool_name"] for t in disc_body["tools"]) == ["get_issue", "list_repos"]

    # GET /tools returns persisted tools
    list_resp = client.get(f"/api/v1/mcp/servers/{server.id}/tools")
    assert list_resp.status_code == 200
    assert list_resp.json()["tools_count"] == 2

    # 2. Failure (502) marks existing tools stale
    fake_ws_fail = _RpcFakeWebSocket(
        lambda req: {
            "type": "mcp_tools_result",
            "server_id": req["server_id"],
            "ok": False,
            "error": "Server crashed during list_tools",
        }
    )
    agent_hub._connections[agent.id] = fake_ws_fail  # type: ignore[assignment]

    fail_resp = client.post(
        f"/api/v1/mcp/servers/{server.id}/tools/discover",
        json={"agent_id": agent.id, "project_id": str(project_id)},
    )
    assert fail_resp.status_code == 502

    stale_tools = list(
        db_session.execute(select(MCPTool).where(MCPTool.server_id == server.id))
        .scalars()
        .all()
    )
    assert len(stale_tools) == 2
    assert all(t.discovery_status == "stale" for t in stale_tools)

    # 3. Empty tool list ([]) succeeds and clears tools_count to 0
    fake_ws_empty = _RpcFakeWebSocket(
        lambda req: {
            "type": "mcp_tools_result",
            "server_id": req["server_id"],
            "tools": [],
        }
    )
    agent_hub._connections[agent.id] = fake_ws_empty  # type: ignore[assignment]

    empty_resp = client.post(
        f"/api/v1/mcp/servers/{server.id}/tools/discover",
        json={"agent_id": agent.id, "project_id": str(project_id)},
    )
    assert empty_resp.status_code == 200
    assert empty_resp.json()["tools_count"] == 0
    assert empty_resp.json()["tools"] == []

    inst = db_session.execute(
        select(Installation).where(Installation.server_id == server.id)
    ).scalar_one()
    assert inst.tools_count == 0


def test_ws_mcp_connection_event_updates_installation_and_logs_transitions(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", TEST_AGENT_TOKEN)
    project_id = _create_project(client)
    server = _seed_server(db_session)

    with client.websocket_connect(
        "/api/v1/agents/ws",
        headers={"x-agent-token": TEST_AGENT_TOKEN},
    ) as ws:
        ws.send_json(
            {
                "type": "register",
                "agent_id": "agent-ws-phase8",
                "agent_name": "WS Phase 8",
                "agent_version": "0.1.0",
                "os_info": {"system": "Windows"},
                "capabilities": {},
            }
        )
        reg_ack = ws.receive_json()
        assert reg_ack["type"] == "registered"

        # Transition 1: disconnected -> connected
        ws.send_json(
            {
                "type": "mcp_connection_event",
                "server_id": str(server.id),
                "project_id": str(project_id),
                "connection_status": "connected",
                "initialized_ok": True,
                "transport": "stdio",
                "latency_ms": 25,
            }
        )
        # Transition 2: connected -> disconnected
        ws.send_json(
            {
                "type": "mcp_connection_event",
                "server_id": str(server.id),
                "project_id": str(project_id),
                "connection_status": "disconnected",
                "initialized_ok": False,
                "transport": "stdio",
                "error_message": "EOF from server",
            }
        )
        # Heartbeat to ensure prior messages were processed synchronously before WS closes
        ws.send_json({"type": "heartbeat"})
        hb_ack = ws.receive_json()
        assert hb_ack["type"] == "heartbeat_ack"

    db_session.expire_all()
    inst = db_session.execute(
        select(Installation).where(Installation.server_id == server.id)
    ).scalar_one()
    assert inst.connection_status == "disconnected"
    assert inst.last_healthy_at is not None

    logs = list(
        db_session.execute(
            select(ActivityLog)
            .where(ActivityLog.project_id == project_id)
            .order_by(ActivityLog.created_at.asc())
        )
        .scalars()
        .all()
    )
    event_types = [row.event_type for row in logs]
    assert "mcp_connected" in event_types
    assert "mcp_disconnected" in event_types


def test_migration_0006_sql_security_and_schema_parity() -> None:
    sql_0006 = MIGRATION_0006_PATH.read_text(encoding="utf-8")
    schema_sql = SCHEMA_SQL_PATH.read_text(encoding="utf-8")

    # Balanced parentheses and single quotes
    assert sql_0006.count("(") == sql_0006.count(")")
    assert sql_0006.count("'") % 2 == 0

    # RLS enabled on both Phase 8 tables and zero public policies
    assert "ALTER TABLE public.mcp_health_checks ENABLE ROW LEVEL SECURITY;" in sql_0006
    assert "ALTER TABLE public.mcp_tools ENABLE ROW LEVEL SECURITY;" in sql_0006
    assert re.search(r"(?i)CREATE\s+POLICY", sql_0006) is None

    # Updated-at trigger present on mcp_tools
    assert "CREATE TRIGGER trg_mcp_tools_set_updated_at" in sql_0006

    # Schema.sql parity
    for marker in (
        "CREATE TABLE IF NOT EXISTS public.mcp_health_checks",
        "CREATE TABLE IF NOT EXISTS public.mcp_tools",
        "ALTER TABLE public.mcp_health_checks ENABLE ROW LEVEL SECURITY;",
        "ALTER TABLE public.mcp_tools ENABLE ROW LEVEL SECURITY;",
        "CREATE TRIGGER trg_mcp_tools_set_updated_at",
    ):
        assert marker in schema_sql
