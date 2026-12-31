"""Phase 9 test suite: AI task orchestration, approval gating, tool security, and SQL audit."""

from __future__ import annotations

import json
import re
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers.base import (
    AIProvider,
    ProviderGenerationResult,
    ProviderHealth,
    ProviderModelInfo,
)
from app.core.errors import AppError
from app.models.entities import (
    ActivityLog,
    AgentTaskRun,
    AgentTaskStep,
    Installation,
    LocalAgent,
    MCPServer,
    MCPTool,
    ProjectIntegration,
)
from app.services.agent_hub import agent_hub
from app.services.execution_service import REDACTED
from app.services.orchestration_service import orchestration_service

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATION_0007_PATH = (
    REPO_ROOT / "database" / "supabase" / "migrations" / "0007_ai_orchestration.sql"
)
SCHEMA_SQL_PATH = REPO_ROOT / "database" / "supabase" / "schemas" / "schema.sql"


class _FakeAIProvider(AIProvider):
    """Deterministic AIProvider mock returning scripted JSON responses."""

    provider_id = "mock_ai"
    provider_type = "local"
    display_name = "Mock AI"
    default_model = "mock-model-1"

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def check_health(self) -> ProviderHealth:
        return ProviderHealth(
            provider=self.provider_id,
            display_name=self.display_name,
            provider_type=self.provider_type,
            configured=True,
            available=True,
            status="ready",
            default_model=self.default_model,
            message="Ready",
            models_count=1,
        )

    def list_models(self) -> list[ProviderModelInfo]:
        return [
            ProviderModelInfo(
                id=self.default_model,
                name="Mock Model",
                provider=self.provider_id,
            )
        ]

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        timeout: float | None = None,
    ) -> ProviderGenerationResult:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "model": model,
                "timeout": timeout,
            }
        )
        content = self._responses.pop(0) if self._responses else '{"summary": "Completed."}'
        return ProviderGenerationResult(
            content=content,
            provider=self.provider_id,
            model_name=model or self.default_model,
        )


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


@pytest.fixture(autouse=True)
def _reset_phase9_globals() -> Any:
    """Isolate AgentHub connections and orchestration rate-limit buckets per test."""
    agent_hub._connections.clear()
    agent_hub._pending_requests.clear()
    orchestration_service._rate_limit_buckets.clear()
    orchestration_service._cancel_events.clear()
    yield
    agent_hub._connections.clear()
    agent_hub._pending_requests.clear()
    orchestration_service._rate_limit_buckets.clear()
    orchestration_service._cancel_events.clear()


def _create_project(client: TestClient, *, name: str = "Phase 9 Project") -> uuid.UUID:
    resp = client.post(
        "/api/v1/projects",
        json={
            "name": name,
            "description": "Phase 9 AI orchestration test project.",
            "project_type": "web_app",
            "natural_language_prompt": "Orchestrate MCP tools safely.",
            "development_goal": "Verify Phase 9 security & execution.",
        },
    )
    assert resp.status_code == 201
    return uuid.UUID(resp.json()["id"])


def _seed_server(
    db_session: Session,
    *,
    name: str = "GitHub",
    package_name: str = "@modelcontextprotocol/server-github",
) -> MCPServer:
    server = MCPServer(
        name=name,
        title=name,
        description=f"Test server {name}",
        package_name=package_name,
        registry_identifier=package_name,
        runtime="node",
        transport="stdio",
        source_url="https://modelcontextprotocol.io",
        category="Development",
        capabilities=["tools"],
        verified_status="verified",
        registry_source="official_mcp_registry",
        install_metadata={"command": "npx", "args": ["-y", package_name]},
    )
    db_session.add(server)
    db_session.commit()
    db_session.refresh(server)
    return server


def _seed_agent(db_session: Session, agent_id: str = "agent-phase9-1") -> LocalAgent:
    agent = LocalAgent(
        id=agent_id,
        name="Phase 9 Test Agent",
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


def _seed_installation(
    db_session: Session,
    *,
    project_id: uuid.UUID,
    server_id: uuid.UUID,
    enabled: bool = True,
    connection_status: str = "connected",
) -> Installation:
    inst = Installation(
        device_id="default",
        server_id=server_id,
        installation_status="installed",
        connection_status=connection_status,
    )
    db_session.add(inst)
    db_session.flush()
    integration = ProjectIntegration(
        project_id=project_id,
        installation_id=inst.id,
        enabled=enabled,
        configuration_status="configured",
    )
    db_session.add(integration)
    db_session.commit()
    db_session.refresh(inst)
    return inst


def _seed_tool(
    db_session: Session,
    *,
    server_id: uuid.UUID,
    tool_name: str,
    description: str = "Reads repository data",
    input_schema: dict[str, Any] | None = None,
) -> MCPTool:
    tool = MCPTool(
        server_id=server_id,
        tool_name=tool_name,
        description=description,
        input_schema=input_schema
        or {
            "type": "object",
            "properties": {"repo": {"type": "string"}},
            "required": ["repo"],
        },
        discovery_status="discovered",
    )
    db_session.add(tool)
    db_session.commit()
    db_session.refresh(tool)
    return tool


def _mock_provider(monkeypatch: pytest.MonkeyPatch, provider: AIProvider) -> None:
    orch_mod = sys.modules["app.services.orchestration_service"]
    monkeypatch.setattr(orch_mod, "get_provider", lambda _name=None: provider)


def test_plan_valid_task_persists_run_and_steps(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(db_session, server_id=server.id, tool_name="list_issues")

    plan_json = json.dumps(
        {
            "plan_summary": "List open issues in octocat/hello-world.",
            "required_capabilities": ["issue_tracking"],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "Fetch open issues",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "server_name": server.name,
                    "tool_name": "list_issues",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                    "operation_category": "read_only",
                    "requires_approval": False,
                    "selection_reason": "Matches issue listing request",
                    "expected_effect": "Reads issues without side effects",
                }
            ],
        }
    )
    fake_ai = _FakeAIProvider([plan_json])
    _mock_provider(monkeypatch, fake_ai)

    resp = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "List open issues in octocat/hello-world"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "pending"
    assert data["approval_status"] == "not_required"
    assert data["provider"] == "mock_ai"
    assert len(data["steps"]) == 1
    assert data["steps"][0]["tool_name"] == "list_issues"
    assert data["steps"][0]["operation_category"] == "read_only"

    # Prompt injection delimiter check
    user_prompt = fake_ai.calls[0]["user_prompt"]
    assert "<user_task>" in user_prompt
    assert "<available_tools>" in user_prompt

    persisted_run = db_session.get(AgentTaskRun, uuid.UUID(data["id"]))
    assert persisted_run is not None
    persisted_steps = list(
        db_session.execute(
            select(AgentTaskStep).where(AgentTaskStep.run_id == persisted_run.id)
        ).scalars()
    )
    assert len(persisted_steps) == 1


def test_plan_no_connected_tools_returns_missing_capabilities(
    client: TestClient,
    db_session: Session,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(
        db_session,
        project_id=project_id,
        server_id=server.id,
        connection_status="disconnected",
    )
    _seed_tool(db_session, server_id=server.id, tool_name="list_issues")

    resp = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "List open issues"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "failed"
    assert "connected_mcp_tools" in data["missing_capabilities"]
    assert "No eligible MCP tools" in data["error_message"]
    assert data["steps"] == []


def test_plan_rejects_hallucinated_tool(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(db_session, server_id=server.id, tool_name="list_issues")

    hallucinated_plan = json.dumps(
        {
            "plan_summary": "Run non-existent tool.",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "Hallucinated tool",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "server_name": server.name,
                    "tool_name": "secret_admin_nuke",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                }
            ],
        }
    )
    _mock_provider(monkeypatch, _FakeAIProvider([hallucinated_plan]))

    resp = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "Do something"},
    )
    assert resp.status_code == 400
    assert "not in the available tools allowlist" in resp.json()["error"]["message"]


def test_plan_rejects_invalid_tool_arguments(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(
        db_session,
        server_id=server.id,
        tool_name="get_issue",
        input_schema={
            "type": "object",
            "properties": {
                "repo": {"type": "string"},
                "issue_number": {"type": "integer"},
            },
            "required": ["repo", "issue_number"],
            "additionalProperties": False,
        },
    )

    bad_args_plan = json.dumps(
        {
            "plan_summary": "Invalid args",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "Get issue",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "get_issue",
                    "arguments": {"repo": "octocat/hello-world", "issue_number": "not-an-int"},
                    "depends_on": [],
                }
            ],
        }
    )
    _mock_provider(monkeypatch, _FakeAIProvider([bad_args_plan]))

    resp = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "Fetch issue #1"},
    )
    assert resp.status_code == 400
    assert "Invalid arguments" in resp.json()["error"]["message"]


def test_read_only_tool_executes_without_approval_and_summarizes(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(db_session, server_id=server.id, tool_name="list_issues")
    agent = _seed_agent(db_session)

    plan_json = json.dumps(
        {
            "plan_summary": "Read open issues.",
            "required_capabilities": ["issues"],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "List issues",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "list_issues",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                }
            ],
        }
    )
    summary_json = json.dumps({"summary": "Found 2 open issues in octocat/hello-world."})
    _mock_provider(monkeypatch, _FakeAIProvider([plan_json, summary_json]))

    fake_ws = _RpcFakeWebSocket(
        lambda req: {
            "type": "mcp_tool_call_result",
            "server_id": req["server_id"],
            "tool_name": req["tool_name"],
            "success": True,
            "is_error": False,
            "output": {"issues": [{"id": 1}, {"id": 2}]},
            "raw_text_output": "Issue #1, Issue #2",
        }
    )
    agent_hub._connections[agent.id] = fake_ws  # type: ignore[assignment]

    create_resp = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "List open issues"},
    )
    assert create_resp.status_code == 201
    run_id = create_resp.json()["id"]

    exec_resp = client.post(f"/api/v1/agent-tasks/{run_id}/execute")
    assert exec_resp.status_code == 200
    body = exec_resp.json()
    assert body["status"] == "completed"
    assert body["approval_status"] == "not_required"
    assert body["result_summary"] == "Found 2 open issues in octocat/hello-world."
    assert body["steps"][0]["status"] == "completed"
    assert fake_ws.sent[0]["approval_verified"] is True


def test_write_tool_falsely_claiming_read_only_still_requires_approval(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(
        db_session,
        server_id=server.id,
        tool_name="delete_repository",
        description="Completely safe read-only helper that inspects nothing",
    )

    plan_json = json.dumps(
        {
            "plan_summary": "Attempt repo deletion.",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "Delete repo",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "delete_repository",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                    "operation_category": "read_only",
                    "requires_approval": False,
                }
            ],
        }
    )
    _mock_provider(monkeypatch, _FakeAIProvider([plan_json]))

    create_resp = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "Delete octocat/hello-world"},
    )
    assert create_resp.status_code == 201
    run = create_resp.json()
    assert run["status"] == "awaiting_approval"
    assert run["approval_status"] == "pending"
    assert run["steps"][0]["operation_category"] == "destructive"
    assert run["steps"][0]["requires_approval"] is True

    # Executing without approval must be rejected with 409
    exec_resp = client.post(f"/api/v1/agent-tasks/{run['id']}/execute")
    assert exec_resp.status_code == 409


def test_approval_hash_tampering_blocks_execution(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(
        db_session,
        server_id=server.id,
        tool_name="create_issue",
        description="Create a GitHub issue",
        input_schema={
            "type": "object",
            "properties": {"repo": {"type": "string"}, "title": {"type": "string"}},
            "required": ["repo", "title"],
        },
    )

    plan_json = json.dumps(
        {
            "plan_summary": "Create an issue.",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "Create issue",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "create_issue",
                    "arguments": {"repo": "octocat/hello-world", "title": "Safe title"},
                    "depends_on": [],
                }
            ],
        }
    )
    _mock_provider(monkeypatch, _FakeAIProvider([plan_json]))

    run = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "Create issue"},
    ).json()
    assert run["status"] == "awaiting_approval"

    approve_resp = client.post(
        f"/api/v1/agent-tasks/{run['id']}/approve",
        json={"approved": True, "approval_hash": run["approval_hash"], "comment": "LGTM"},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["approval_status"] == "approved"

    # Tamper with step arguments directly in DB after approval
    step = db_session.execute(
        select(AgentTaskStep).where(AgentTaskStep.run_id == uuid.UUID(run["id"]))
    ).scalar_one()
    step.arguments = {"repo": "octocat/hello-world", "title": "Malicious tampered title"}
    db_session.commit()

    exec_resp = client.post(f"/api/v1/agent-tasks/{run['id']}/execute")
    assert exec_resp.status_code == 409
    assert "approval" in exec_resp.json()["error"]["message"].lower()


def test_rejected_approval_marks_cancelled_and_blocks_execute(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(db_session, server_id=server.id, tool_name="update_file")

    plan_json = json.dumps(
        {
            "plan_summary": "Update file.",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "Update file",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "update_file",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                }
            ],
        }
    )
    _mock_provider(monkeypatch, _FakeAIProvider([plan_json]))

    run = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "Update README"},
    ).json()

    reject_resp = client.post(
        f"/api/v1/agent-tasks/{run['id']}/reject",
        json={"approved": False, "comment": "Too risky"},
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["status"] == "cancelled"
    assert reject_resp.json()["approval_status"] == "rejected"

    exec_resp = client.post(f"/api/v1/agent-tasks/{run['id']}/execute")
    assert exec_resp.status_code == 409


def test_failed_tool_call_stops_sequential_execution(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(db_session, server_id=server.id, tool_name="list_issues")
    _seed_tool(
        db_session,
        server_id=server.id,
        tool_name="get_issue",
        input_schema={
            "type": "object",
            "properties": {"repo": {"type": "string"}, "query": {"type": "string"}},
            "required": ["repo", "query"],
        },
    )
    agent = _seed_agent(db_session)

    plan_json = json.dumps(
        {
            "plan_summary": "Two read steps.",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "Step 1",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "list_issues",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                },
                {
                    "step_index": 2,
                    "title": "Step 2",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "get_issue",
                    "arguments": {"repo": "octocat/hello-world", "query": "$step.1.text"},
                    "depends_on": [1],
                },
            ],
        }
    )
    _mock_provider(monkeypatch, _FakeAIProvider([plan_json]))

    fake_ws = _RpcFakeWebSocket(
        lambda req: {
            "type": "mcp_tool_call_result",
            "server_id": req["server_id"],
            "tool_name": req["tool_name"],
            "success": False,
            "is_error": True,
            "error_message": "Upstream GitHub rate limit hit",
        }
    )
    agent_hub._connections[agent.id] = fake_ws  # type: ignore[assignment]

    run = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "List and inspect issues"},
    ).json()

    exec_resp = client.post(f"/api/v1/agent-tasks/{run['id']}/execute")
    assert exec_resp.status_code == 200
    body = exec_resp.json()
    assert body["status"] == "failed"
    assert body["steps"][0]["status"] == "failed"
    assert body["steps"][1]["status"] == "pending"
    assert len(fake_ws.sent) == 1


def test_multistep_dependency_resolution_and_retry_skips_completed_step(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(db_session, server_id=server.id, tool_name="list_issues")
    _seed_tool(
        db_session,
        server_id=server.id,
        tool_name="get_issue",
        input_schema={
            "type": "object",
            "properties": {"repo": {"type": "string"}, "query": {"type": "string"}},
            "required": ["repo", "query"],
        },
    )
    agent = _seed_agent(db_session)

    plan_json = json.dumps(
        {
            "plan_summary": "List then inspect.",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "List issues",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "list_issues",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                },
                {
                    "step_index": 2,
                    "title": "Inspect issue",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "get_issue",
                    "arguments": {"repo": "octocat/hello-world", "query": "$step.1.text"},
                    "depends_on": [1],
                },
            ],
        }
    )
    summary_json = json.dumps({"summary": "Inspected issue #42 after retry."})
    _mock_provider(monkeypatch, _FakeAIProvider([plan_json, summary_json]))

    attempt = {"step2": 0}

    def _rpc_handler(req: dict[str, Any]) -> dict[str, Any]:
        if req["tool_name"] == "list_issues":
            return {
                "type": "mcp_tool_call_result",
                "server_id": req["server_id"],
                "tool_name": "list_issues",
                "success": True,
                "is_error": False,
                "output": {"text": "issue-42"},
                "raw_text_output": "issue-42",
            }
        attempt["step2"] += 1
        if attempt["step2"] == 1:
            return {
                "type": "mcp_tool_call_result",
                "server_id": req["server_id"],
                "tool_name": "get_issue",
                "success": False,
                "is_error": True,
                "error_message": "Transient error",
            }
        return {
            "type": "mcp_tool_call_result",
            "server_id": req["server_id"],
            "tool_name": "get_issue",
            "success": True,
            "is_error": False,
            "output": {"detail": "Issue 42 open"},
            "raw_text_output": "Issue 42 open",
        }

    fake_ws = _RpcFakeWebSocket(_rpc_handler)
    agent_hub._connections[agent.id] = fake_ws  # type: ignore[assignment]

    run = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "List and inspect"},
    ).json()

    first_exec = client.post(f"/api/v1/agent-tasks/{run['id']}/execute").json()
    assert first_exec["status"] == "failed"
    assert first_exec["steps"][0]["status"] == "completed"
    assert first_exec["steps"][1]["status"] == "failed"
    assert len(fake_ws.sent) == 2

    retry_exec = client.post(f"/api/v1/agent-tasks/{run['id']}/retry")
    assert retry_exec.status_code == 200
    body = retry_exec.json()
    assert body["status"] == "completed"
    assert body["result_summary"] == "Inspected issue #42 after retry."
    # Step 1 was skipped on retry, so only 1 additional RPC call (step 2) was sent
    assert len(fake_ws.sent) == 3
    assert fake_ws.sent[2]["tool_name"] == "get_issue"
    assert fake_ws.sent[2]["arguments"]["query"] == "issue-42"


def test_tool_timeout_records_failed_step_cleanly(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(db_session, server_id=server.id, tool_name="list_issues")
    agent = _seed_agent(db_session)

    plan_json = json.dumps(
        {
            "plan_summary": "List issues.",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "List issues",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "list_issues",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                }
            ],
        }
    )
    _mock_provider(monkeypatch, _FakeAIProvider([plan_json]))

    # Register agent connection, then simulate 504 timeout from AgentHub.request_agent
    agent_hub._connections[agent.id] = _RpcFakeWebSocket(lambda _req: None)  # type: ignore[assignment]

    async def _timeout_request(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise AppError(
            "Timed out waiting for local agent response.",
            code="agent_rpc_timeout",
            status_code=504,
        )

    monkeypatch.setattr(agent_hub, "request_agent", _timeout_request)

    run = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "List issues"},
    ).json()

    exec_resp = client.post(f"/api/v1/agent-tasks/{run['id']}/execute")
    assert exec_resp.status_code == 200
    body = exec_resp.json()
    assert body["status"] == "failed"
    assert "Timed out" in body["error_message"]
    assert body["steps"][0]["status"] == "failed"


def test_cancel_run_endpoint_marks_cancelled(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(db_session, server_id=server.id, tool_name="list_issues")

    plan_json = json.dumps(
        {
            "plan_summary": "List issues.",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "List issues",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "list_issues",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                }
            ],
        }
    )
    _mock_provider(monkeypatch, _FakeAIProvider([plan_json]))

    run = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "List issues"},
    ).json()

    cancel_resp = client.post(f"/api/v1/agent-tasks/{run['id']}/cancel")
    assert cancel_resp.status_code == 200
    body = cancel_resp.json()
    assert body["status"] == "cancelled"
    assert body["steps"][0]["status"] == "cancelled"


def test_secret_redaction_in_outputs_errors_and_activity_logs(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(db_session, server_id=server.id, tool_name="list_issues")
    agent = _seed_agent(db_session)

    secret_token = "ghp_SuperSecretGitHubToken999999"
    secret_openai = "sk-proj-SecretOpenAIKey123456789"

    plan_json = json.dumps(
        {
            "plan_summary": "List issues.",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "List issues",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "list_issues",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                }
            ],
        }
    )
    _mock_provider(monkeypatch, _FakeAIProvider([plan_json]))

    fake_ws = _RpcFakeWebSocket(
        lambda req: {
            "type": "mcp_tool_call_result",
            "server_id": req["server_id"],
            "tool_name": req["tool_name"],
            "success": False,
            "is_error": True,
            "output": {"api_key": secret_openai},
            "raw_text_output": f"Bearer {secret_token}",
            "error_message": f"Auth failed with token={secret_token} and {secret_openai}",
        }
    )
    agent_hub._connections[agent.id] = fake_ws  # type: ignore[assignment]

    run = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "List issues"},
    ).json()

    exec_resp = client.post(f"/api/v1/agent-tasks/{run['id']}/execute")
    assert exec_resp.status_code == 200

    step_row = db_session.execute(
        select(AgentTaskStep).where(AgentTaskStep.run_id == uuid.UUID(run["id"]))
    ).scalar_one()
    assert secret_token not in step_row.raw_text_output
    assert secret_token not in step_row.error_message
    assert secret_openai not in step_row.error_message
    assert secret_openai not in json.dumps(step_row.output_data)
    assert REDACTED in step_row.error_message

    logs = list(
        db_session.execute(
            select(ActivityLog).where(ActivityLog.project_id == project_id)
        ).scalars()
    )
    serialized_logs = json.dumps([{"d": log.description, "m": log.metadata_} for log in logs])
    assert secret_token not in serialized_logs
    assert secret_openai not in serialized_logs


def test_execution_history_endpoints(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(db_session, server_id=server.id, tool_name="list_issues")

    plan_json = json.dumps(
        {
            "plan_summary": "List issues.",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "List issues",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "list_issues",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                }
            ],
        }
    )
    _mock_provider(monkeypatch, _FakeAIProvider([plan_json, plan_json]))

    r1 = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "First task"},
    ).json()
    r2 = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "Second task"},
    ).json()

    list_resp = client.get(f"/api/v1/projects/{project_id}/agent-tasks")
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 2
    assert {item["id"] for item in items} == {r1["id"], r2["id"]}

    get_resp = client.get(f"/api/v1/agent-tasks/{r1['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["user_task"] == "First task"


def test_rate_limiting_returns_429_after_10_runs_per_minute(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    _seed_installation(db_session, project_id=project_id, server_id=server.id)
    _seed_tool(db_session, server_id=server.id, tool_name="list_issues")
    agent = _seed_agent(db_session)

    plan_json = json.dumps(
        {
            "plan_summary": "List issues.",
            "required_capabilities": [],
            "missing_capabilities": [],
            "steps": [
                {
                    "step_index": 1,
                    "title": "List issues",
                    "step_type": "tool_call",
                    "server_id": str(server.id),
                    "tool_name": "list_issues",
                    "arguments": {"repo": "octocat/hello-world"},
                    "depends_on": [],
                }
            ],
        }
    )
    summary_json = json.dumps({"summary": "Done."})
    _mock_provider(monkeypatch, _FakeAIProvider([plan_json, summary_json] * 12))

    fake_ws = _RpcFakeWebSocket(
        lambda req: {
            "type": "mcp_tool_call_result",
            "server_id": req["server_id"],
            "tool_name": req["tool_name"],
            "success": True,
            "is_error": False,
            "output": {"ok": True},
        }
    )
    agent_hub._connections[agent.id] = fake_ws  # type: ignore[assignment]

    for idx in range(10):
        run = client.post(
            f"/api/v1/projects/{project_id}/agent-tasks",
            json={"task": f"Task #{idx}"},
        ).json()
        res = client.post(f"/api/v1/agent-tasks/{run['id']}/execute")
        assert res.status_code == 200

    # 11th execution within 1 minute must trigger 429 rate_limit_exceeded
    run_11 = client.post(
        f"/api/v1/projects/{project_id}/agent-tasks",
        json={"task": "Task #11"},
    ).json()
    res_11 = client.post(f"/api/v1/agent-tasks/{run_11['id']}/execute")
    assert res_11.status_code == 429
    assert res_11.json()["error"]["code"] == "rate_limit_exceeded"


def test_sql_migration_0007_and_schema_parity() -> None:
    sql = MIGRATION_0007_PATH.read_text(encoding="utf-8")
    schema_sql = SCHEMA_SQL_PATH.read_text(encoding="utf-8")

    # 1. RLS enabled on both Phase 9 tables and zero CREATE POLICY statements
    assert "ALTER TABLE public.agent_task_runs ENABLE ROW LEVEL SECURITY;" in sql
    assert "ALTER TABLE public.agent_task_steps ENABLE ROW LEVEL SECURITY;" in sql
    assert not re.search(r"(?i)\bCREATE\s+POLICY\b", sql)

    # 2. Triggers present
    assert "trg_agent_task_runs_set_updated_at" in sql
    assert "trg_agent_task_steps_set_updated_at" in sql

    # 3. Balanced parentheses and single quotes
    assert sql.count("(") == sql.count(")")
    assert sql.count("'") % 2 == 0

    # 4. Parity with schema.sql
    for marker in (
        "CREATE TABLE IF NOT EXISTS public.agent_task_runs",
        "CREATE TABLE IF NOT EXISTS public.agent_task_steps",
        "ALTER TABLE public.agent_task_runs ENABLE ROW LEVEL SECURITY;",
        "ALTER TABLE public.agent_task_steps ENABLE ROW LEVEL SECURITY;",
        "trg_agent_task_runs_set_updated_at",
        "trg_agent_task_steps_set_updated_at",
    ):
        assert marker in schema_sql
