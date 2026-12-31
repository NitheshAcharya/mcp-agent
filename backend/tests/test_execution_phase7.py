"""Phase 7 test suite: local agent hub, WebSocket auth, execution jobs, security, and SQL."""

from __future__ import annotations

import asyncio
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.core.config import settings
from app.models.entities import (
    ActivityLog,
    ExecutionJob,
    Installation,
    LocalAgent,
    MCPServer,
    ProjectIntegration,
    SetupPlan,
)
from app.services.agent_hub import agent_hub, verify_agent_token
from app.services.execution_service import REDACTED, redact_payload, redact_text

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATION_0005_PATH = (
    REPO_ROOT / "database" / "supabase" / "migrations" / "0005_local_agents_execution.sql"
)
SCHEMA_SQL_PATH = REPO_ROOT / "database" / "supabase" / "schemas" / "schema.sql"

TEST_AGENT_TOKEN = "test-shared-local-agent-token-xyz-987654321"


@pytest.fixture(autouse=True)
def _clean_agent_hub() -> Any:
    """Ensure the process-wide agent hub has no leftover fake connections."""
    agent_hub._connections.clear()
    yield
    agent_hub._connections.clear()


def _create_project(client: TestClient, *, name: str = "Phase 7 Project") -> uuid.UUID:
    resp = client.post(
        "/api/v1/projects",
        json={
            "name": name,
            "description": "Execution orchestration test project.",
            "project_type": "web_app",
            "natural_language_prompt": "Install approved MCP servers safely.",
            "development_goal": "Execute approved setup plans via local agent.",
        },
    )
    assert resp.status_code == 201
    return uuid.UUID(resp.json()["id"])


def _seed_server(
    db_session: Session,
    *,
    name: str = "Filesystem",
    package_name: str = "@modelcontextprotocol/server-filesystem",
    runtime: str = "node",
) -> MCPServer:
    server = MCPServer(
        name=name,
        title=name,
        description=f"Test server {name}",
        package_name=package_name,
        runtime=runtime,
        transport="stdio",
        source_url="https://modelcontextprotocol.io",
        category="Development",
        capabilities=["file_access"],
        verified_status="verified",
        registry_source="official_mcp_registry",
    )
    db_session.add(server)
    db_session.commit()
    db_session.refresh(server)
    return server


def _seed_setup_plan(
    db_session: Session,
    *,
    project_id: uuid.UUID,
    server_id: uuid.UUID,
    status: str = "approved",
    installation_method: str = "npm",
    plan_data: dict[str, Any] | None = None,
    user_config: dict[str, Any] | None = None,
) -> SetupPlan:
    default_plan_data: dict[str, Any] = {
        "installation_method": installation_method,
        "installation_target": "@modelcontextprotocol/server-filesystem",
        "package_name": "@modelcontextprotocol/server-filesystem",
        "server_name": "Filesystem",
        "required_env_vars": [],
    }
    if plan_data is not None:
        default_plan_data = plan_data
    plan = SetupPlan(
        project_id=project_id,
        server_id=server_id,
        status=status,
        setup_complexity="low",
        installation_method=installation_method,
        plan_data=default_plan_data,
        user_config=user_config if user_config is not None else {},
        approval_history=[],
        approval_notes="",
        approved_at=datetime.now(UTC) if status == "approved" else None,
        rejected_at=datetime.now(UTC) if status == "rejected" else None,
    )
    db_session.add(plan)
    db_session.commit()
    db_session.refresh(plan)
    return plan


class _FakeWebSocket:
    """In-memory stand-in for recording messages sent by AgentHub."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def send_json(self, payload: dict[str, Any]) -> None:
        self.sent.append(payload)


def test_verify_agent_token_fail_closed_and_constant_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", "")
    assert verify_agent_token("") is False
    assert verify_agent_token(None) is False
    assert verify_agent_token("anything") is False

    monkeypatch.setattr(settings, "local_agent_token", "   ")
    assert verify_agent_token("   ") is False

    monkeypatch.setattr(settings, "local_agent_token", TEST_AGENT_TOKEN)
    assert verify_agent_token(None) is False
    assert verify_agent_token("") is False
    assert verify_agent_token("wrong-token") is False
    assert verify_agent_token(TEST_AGENT_TOKEN) is True
    assert verify_agent_token(f"  {TEST_AGENT_TOKEN}  ") is True


def test_agents_status_unconfigured_configured_and_online_offline_merge(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Unconfigured auth
    monkeypatch.setattr(settings, "local_agent_token", "")
    resp = client.get("/api/v1/agents/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["auth_configured"] is False
    assert body["online_count"] == 0
    assert body["agents"] == []

    # Seed one persisted online agent (not actually connected in hub) and one connected
    now = datetime.now(UTC)
    agent_a = LocalAgent(
        id="agent-live",
        name="Live Agent",
        status="online",
        agent_version="0.1.0",
        os_info="Windows 11",
        capabilities={"runtimes": {"node": True}},
        connected_at=now,
        last_heartbeat_at=now,
    )
    agent_b = LocalAgent(
        id="agent-stale",
        name="Stale Agent",
        status="online",
        agent_version="0.1.0",
        os_info="Linux",
        capabilities={},
        connected_at=now,
        last_heartbeat_at=now,
    )
    db_session.add_all([agent_a, agent_b])
    db_session.commit()

    monkeypatch.setattr(settings, "local_agent_token", TEST_AGENT_TOKEN)
    asyncio.run(agent_hub.register("agent-live", _FakeWebSocket()))  # type: ignore[arg-type]

    resp2 = client.get("/api/v1/agents/status")
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert body2["auth_configured"] is True
    assert body2["online_count"] == 1
    by_id = {a["id"]: a for a in body2["agents"]}
    assert by_id["agent-live"]["connected"] is True
    assert by_id["agent-live"]["status"] == "online"
    assert by_id["agent-stale"]["connected"] is False
    assert by_id["agent-stale"]["status"] == "offline"


def test_websocket_auth_rejects_missing_wrong_and_empty_server_token(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Empty server token -> fail-closed even if client sends a token
    monkeypatch.setattr(settings, "local_agent_token", "")
    with (
        pytest.raises(WebSocketDisconnect) as exc_empty,
        client.websocket_connect(
            "/api/v1/agents/ws",
            headers={"X-Agent-Token": TEST_AGENT_TOKEN},
        ),
    ):
        pass
    assert exc_empty.value.code == 4401

    # Configured server token -> reject missing and wrong tokens
    monkeypatch.setattr(settings, "local_agent_token", TEST_AGENT_TOKEN)
    with pytest.raises(WebSocketDisconnect) as exc_missing, client.websocket_connect(
        "/api/v1/agents/ws"
    ):
        pass
    assert exc_missing.value.code == 4401

    with (
        pytest.raises(WebSocketDisconnect) as exc_wrong,
        client.websocket_connect(
            "/api/v1/agents/ws",
            headers={"X-Agent-Token": "wrong-token"},
        ),
    ):
        pass
    assert exc_wrong.value.code == 4401


def test_websocket_register_heartbeat_and_disconnect_marks_offline(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", TEST_AGENT_TOKEN)

    with client.websocket_connect(
        "/api/v1/agents/ws",
        headers={"X-Agent-Token": TEST_AGENT_TOKEN},
    ) as ws:
        ws.send_json(
            {
                "type": "register",
                "agent_id": "ws-agent-1",
                "agent_name": "Dev Machine",
                "agent_version": "0.1.0",
                "os_info": {
                    "system": "Windows",
                    "release": "11",
                    "machine": "AMD64",
                    "python_version": "3.11.9",
                },
                "capabilities": {
                    "runtimes": {"node": True, "python": True},
                    "secret_token": "should-not-be-saved",
                },
            }
        )
        reg_ack = ws.receive_json()
        assert reg_ack["type"] == "registered"
        assert reg_ack["agent_id"] == "ws-agent-1"
        assert agent_hub.is_connected("ws-agent-1") is True

        ws.send_json({"type": "heartbeat", "agent_id": "ws-agent-1"})
        hb_ack = ws.receive_json()
        assert hb_ack["type"] == "heartbeat_ack"
        assert hb_ack["agent_id"] == "ws-agent-1"

        status_resp = client.get("/api/v1/agents/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["online_count"] == 1

    # After disconnect, agent is removed from hub and marked offline in DB
    assert agent_hub.is_connected("ws-agent-1") is False
    db_session.expire_all()
    row = db_session.execute(
        select(LocalAgent).where(LocalAgent.id == "ws-agent-1")
    ).scalar_one()
    assert row.status == "offline"
    assert "should-not-be-saved" not in str(row.capabilities)
    assert row.last_heartbeat_at is not None


def test_create_execution_job_approved_queues_when_offline(
    client: TestClient,
    db_session: Session,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    plan = _seed_setup_plan(db_session, project_id=project_id, server_id=server.id)

    resp = client.post(
        f"/api/v1/projects/{project_id}/execution-jobs",
        json={
            "setup_plan_id": str(plan.id),
            "target_client": "vscode",
            "overwrite_approved": True,
        },
    )
    assert resp.status_code == 201
    job = resp.json()
    assert job["project_id"] == str(project_id)
    assert job["setup_plan_id"] == str(plan.id)
    assert job["server_id"] == str(server.id)
    assert job["approval_status"] == "approved"
    assert job["status"] == "queued"
    assert job["agent_id"] is None
    assert job["result"]["target_client"] == "vscode"
    assert job["result"]["overwrite_approved"] is True

    # Activity log recorded
    logs = (
        db_session.execute(
            select(ActivityLog).where(
                ActivityLog.project_id == project_id,
                ActivityLog.event_type == "execution_job_created",
            )
        )
        .scalars()
        .all()
    )
    assert len(logs) == 1

    # Listed under project execution-jobs and fetchable by job id
    list_resp = client.get(f"/api/v1/projects/{project_id}/execution-jobs")
    assert list_resp.status_code == 200
    assert any(item["id"] == job["id"] for item in list_resp.json())

    get_resp = client.get(f"/api/v1/execution-jobs/{job['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == job["id"]


@pytest.mark.parametrize(
    "bad_status",
    ["draft", "needs_information", "under_review", "rejected"],
)
def test_create_execution_job_rejects_unapproved_plans(
    client: TestClient,
    db_session: Session,
    bad_status: str,
) -> None:
    project_id = _create_project(client)
    server = _seed_server(db_session)
    plan = _seed_setup_plan(
        db_session,
        project_id=project_id,
        server_id=server.id,
        status=bad_status,
    )

    resp = client.post(
        f"/api/v1/projects/{project_id}/execution-jobs",
        json={"setup_plan_id": str(plan.id)},
    )
    assert resp.status_code == 409
    assert "approved" in resp.json()["error"]["message"].lower()
    assert db_session.execute(select(ExecutionJob)).scalars().all() == []


def test_create_execution_job_mismatch_unknown_and_invalid_uuid(
    client: TestClient,
    db_session: Session,
) -> None:
    proj_a = _create_project(client, name="Project A")
    proj_b = _create_project(client, name="Project B")
    server = _seed_server(db_session)
    plan_b = _seed_setup_plan(db_session, project_id=proj_b, server_id=server.id)

    # Plan belongs to Project B, requested under Project A -> 404
    mismatch = client.post(
        f"/api/v1/projects/{proj_a}/execution-jobs",
        json={"setup_plan_id": str(plan_b.id)},
    )
    assert mismatch.status_code == 404

    # Unknown project -> 404
    unknown_proj = uuid.uuid4()
    not_found = client.post(
        f"/api/v1/projects/{unknown_proj}/execution-jobs",
        json={"setup_plan_id": str(plan_b.id)},
    )
    assert not_found.status_code == 404

    # Unknown job ID -> 404
    assert client.get(f"/api/v1/execution-jobs/{uuid.uuid4()}").status_code == 404

    # Invalid UUID -> 422
    assert (
        client.post(
            "/api/v1/projects/not-a-uuid/execution-jobs",
            json={"setup_plan_id": str(plan_b.id)},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/projects/{proj_a}/execution-jobs",
            json={"setup_plan_id": "not-a-uuid"},
        ).status_code
        == 422
    )
    assert client.get("/api/v1/execution-jobs/not-a-uuid").status_code == 422


def test_ws_dispatch_progress_lifecycle_syncs_installation_and_strips_secrets(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", TEST_AGENT_TOKEN)
    project_id = _create_project(client)
    server = _seed_server(db_session)
    plan = _seed_setup_plan(
        db_session,
        project_id=project_id,
        server_id=server.id,
        plan_data={
            "installation_method": "npm",
            "installation_target": "@modelcontextprotocol/server-filesystem",
            "package_name": "@modelcontextprotocol/server-filesystem",
            "api_key": "<API_KEY>",
            "raw_token": "sk-shouldNeverBeDispatched123456",
        },
        user_config={
            "github_token": "ghp_superSecretTokenValue987654",
            "env": {"SAFE_VAR": "ok", "OPENAI_API_KEY": "sk-secretValueInUserConfig999"},
        },
    )

    with client.websocket_connect(
        "/api/v1/agents/ws",
        headers={"X-Agent-Token": TEST_AGENT_TOKEN},
    ) as ws:
        ws.send_json({"type": "register", "agent_id": "exec-agent-1", "agent_name": "Runner"})
        assert ws.receive_json()["type"] == "registered"

        create_resp = client.post(
            f"/api/v1/projects/{project_id}/execution-jobs",
            json={"setup_plan_id": str(plan.id), "target_client": "cursor"},
        )
        assert create_resp.status_code == 201
        job_data = create_resp.json()
        job_id = job_data["id"]
        assert job_data["status"] == "agent_connected"
        assert job_data["agent_id"] == "exec-agent-1"

        dispatched = ws.receive_json()
        assert dispatched["type"] == "execute_job"
        assert dispatched["job_id"] == job_id
        assert dispatched["approval_status"] == "approved"
        # Placeholders preserved, raw secrets stripped before dispatch
        assert dispatched["plan_data"]["api_key"] == "<API_KEY>"
        assert "raw_token" not in dispatched["plan_data"]
        assert "github_token" not in dispatched["user_config"]
        assert "OPENAI_API_KEY" not in dispatched["user_config"]["env"]
        assert dispatched["user_config"]["env"]["SAFE_VAR"] == "ok"

        # Stream full progress lifecycle
        for status_val, pct in (
            ("validating", 10),
            ("installing", 35),
            ("configuring", 70),
            ("verifying", 90),
            ("completed", 100),
        ):
            ws.send_json(
                {
                    "type": "job_update",
                    "job_id": job_id,
                    "status": status_val,
                    "stage": status_val,
                    "progress": pct,
                    "message": f"Stage {status_val} ok",
                    "installed_version": "1.2.3" if status_val == "completed" else None,
                }
            )
            # Round-trip ping so the server processes the preceding job_update before checking DB
            ws.send_json({"type": "heartbeat", "agent_id": "exec-agent-1"})
            assert ws.receive_json()["type"] == "heartbeat_ack"

    final_resp = client.get(f"/api/v1/execution-jobs/{job_id}")
    assert final_resp.status_code == 200
    final_job = final_resp.json()
    assert final_job["status"] == "completed"
    assert final_job["progress_pct"] == 100
    assert final_job["started_at"] is not None
    assert final_job["completed_at"] is not None
    stages = [entry["status"] for entry in final_job["logs"]]
    for expected in ("agent_connected", "validating", "installing", "configuring", "verifying"):
        assert expected in stages
    assert "completed" in stages

    db_session.expire_all()
    installation = db_session.execute(
        select(Installation).where(Installation.server_id == server.id)
    ).scalar_one()
    assert installation.installation_status == "installed"
    assert installation.installed_version == "1.2.3"

    integration = db_session.execute(
        select(ProjectIntegration).where(
            ProjectIntegration.project_id == project_id,
            ProjectIntegration.installation_id == installation.id,
        )
    ).scalar_one()
    assert integration.configuration_status == "configured"


def test_agent_job_ownership_spoofing_is_rejected(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", TEST_AGENT_TOKEN)
    project_id = _create_project(client)
    server = _seed_server(db_session)
    plan = _seed_setup_plan(db_session, project_id=project_id, server_id=server.id)

    with (
        client.websocket_connect(
            "/api/v1/agents/ws",
            headers={"X-Agent-Token": TEST_AGENT_TOKEN},
        ) as ws_owner,
        client.websocket_connect(
            "/api/v1/agents/ws",
            headers={"X-Agent-Token": TEST_AGENT_TOKEN},
        ) as ws_spoof,
    ):
        ws_owner.send_json({"type": "register", "agent_id": "owner-agent"})
        assert ws_owner.receive_json()["type"] == "registered"
        ws_spoof.send_json({"type": "register", "agent_id": "spoof-agent"})
        assert ws_spoof.receive_json()["type"] == "registered"

        resp = client.post(
            f"/api/v1/projects/{project_id}/execution-jobs",
            json={"setup_plan_id": str(plan.id), "agent_id": "owner-agent"},
        )
        assert resp.status_code == 201
        job_id = resp.json()["id"]
        assert ws_owner.receive_json()["type"] == "execute_job"

        # Spoofing agent attempts to mark owner's job as completed
        ws_spoof.send_json(
            {
                "type": "job_update",
                "job_id": job_id,
                "status": "completed",
                "progress": 100,
                "message": "Spoofed completion!",
            }
        )
        ws_spoof.send_json({"type": "heartbeat", "agent_id": "spoof-agent"})
        assert ws_spoof.receive_json()["type"] == "heartbeat_ack"

    check = client.get(f"/api/v1/execution-jobs/{job_id}").json()
    assert check["status"] == "agent_connected"
    assert check["agent_id"] == "owner-agent"
    assert all("Spoofed" not in entry.get("message", "") for entry in check["logs"])


def test_secret_redaction_on_incoming_job_update_and_helpers(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", TEST_AGENT_TOKEN)
    project_id = _create_project(client)
    server = _seed_server(db_session)
    plan = _seed_setup_plan(db_session, project_id=project_id, server_id=server.id)

    secret_sk = "sk-proj1234567890ABCDEFGH"
    secret_bearer = "Bearer superSecretBearerValue123"
    secret_db_uri = "postgresql://admin:UltraSecretPass99@db.example.com:5432/prod"
    secret_gh = "ghp_1234567890abcdefghij"

    assert secret_sk not in redact_text(f"err {secret_sk}")
    assert REDACTED in redact_text(f"auth {secret_bearer}")
    assert "UltraSecretPass99" not in redact_text(secret_db_uri)
    redacted_dict = redact_payload({"api_key": "raw123", "max_tokens": 100, "note": secret_gh})
    assert redacted_dict["api_key"] == REDACTED
    assert redacted_dict["max_tokens"] == 100
    assert secret_gh not in redacted_dict["note"]

    with client.websocket_connect(
        "/api/v1/agents/ws",
        headers={"X-Agent-Token": TEST_AGENT_TOKEN},
    ) as ws:
        ws.send_json({"type": "register", "agent_id": "redact-agent"})
        assert ws.receive_json()["type"] == "registered"

        resp = client.post(
            f"/api/v1/projects/{project_id}/execution-jobs",
            json={"setup_plan_id": str(plan.id), "agent_id": "redact-agent"},
        )
        assert resp.status_code == 201
        job_id = resp.json()["id"]
        assert ws.receive_json()["type"] == "execute_job"

        ws.send_json(
            {
                "type": "job_update",
                "job_id": job_id,
                "status": "failed",
                "progress": 35,
                "message": (
                    f"Failed using {secret_sk}, Authorization: {secret_bearer}, "
                    f"db={secret_db_uri}, token={TEST_AGENT_TOKEN}"
                ),
                "error": f"Bad creds {secret_gh} and OPENAI_API_KEY={secret_sk}",
                "details": {"connection_string": secret_db_uri},
            }
        )
        ws.send_json({"type": "heartbeat", "agent_id": "redact-agent"})
        assert ws.receive_json()["type"] == "heartbeat_ack"

    persisted = client.get(f"/api/v1/execution-jobs/{job_id}").json()
    serialized = str(persisted)
    for leaked in (
        secret_sk,
        "superSecretBearerValue123",
        "UltraSecretPass99",
        secret_gh,
        TEST_AGENT_TOKEN,
    ):
        assert leaked not in serialized
    assert REDACTED in persisted["error_message"]
    assert persisted["result"]["details"]["connection_string"] == REDACTED


def test_secret_redaction_extended_patterns_and_job_update_persistence(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", TEST_AGENT_TOKEN)
    project_id = _create_project(client, name="Phase 7 Extended Redaction")
    server = _seed_server(db_session, name="ExtendedRedaction")
    plan = _seed_setup_plan(db_session, project_id=project_id, server_id=server.id)

    mysql_url = "mysql://root:MysqlPass99@db.example.com:3306/app"
    redis_url = "redis://:RedisPass88@cache.example.com:6379/0"
    mongo_url = "mongodb+srv://appuser:MongoPass77@cluster.example.net/db"
    amqp_url = "amqp://mqadmin:AmqpPass66@broker.example.com:5672/"
    https_cred_url = "https://alice:HttpsPass55@api.example.com/mcp"
    env_secret = "MY_APP_SECRET=SuperSecretAssign44"
    env_secret_colon = "client_secret: \"ColonSecret33\""
    env_passwd = "DB_PASSWD=PasswdAssign22"
    env_cred = "API_CREDENTIAL='CredAssign11'"
    google_key = "AIzaSyD1234567890abcdefghijklmnopqrs"
    ghs_tok = "ghs_1234567890abcdefghij"
    ghu_tok = "ghu_0987654321jihgfedcba"
    ghr_tok = "ghr_1122334455aabbccddee"
    gho_tok = "gho_5544332211eeddccbbaa"
    gh_pat = "github_pat_11AABBCC001122334455"
    slack_tok = "xoxa-1234567890-abcdef"
    aws_key = "AKIAIOSFODNN7EXAMPLE"
    jwt_tok = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NSJ9.signaturePartHere"
    groq_key = "gsk_1234567890abcdefghij"
    anthropic_key = "sk-ant-api03-1234567890abcdef"

    combined = (
        f"{mysql_url} {redis_url} {mongo_url} {amqp_url} {https_cred_url} "
        f"{env_secret} {env_secret_colon} {env_passwd} {env_cred} {google_key} "
        f"{ghs_tok} {ghu_tok} {ghr_tok} {gho_tok} {gh_pat} {slack_tok} "
        f"{aws_key} {jwt_tok} {groq_key} {anthropic_key}"
    )
    cleaned = redact_text(combined)
    for leaked in (
        "MysqlPass99",
        "RedisPass88",
        "MongoPass77",
        "AmqpPass66",
        "HttpsPass55",
        "SuperSecretAssign44",
        "ColonSecret33",
        "PasswdAssign22",
        "CredAssign11",
        google_key,
        ghs_tok,
        ghu_tok,
        ghr_tok,
        gho_tok,
        gh_pat,
        slack_tok,
        aws_key,
        jwt_tok,
        groq_key,
        anthropic_key,
    ):
        assert leaked not in cleaned, f"Secret leaked after redact_text: {leaked}"

    # Verify idempotency (already-redacted values must not accumulate brackets)
    assert redact_text(cleaned) == cleaned
    assert "]]" not in redact_text("MY_TOKEN=[REDACTED] Bearer [REDACTED]")

    # Verify non-secret counters preserved even in free-form text
    assert "max_tokens=256" in redact_text("max_tokens=256 prompt_tokens=12 total_tokens=268")

    # Verify recursive payload redaction covers all secret key markers and preserves counters
    redacted_dict = redact_payload(
        {
            "api_key": "k1",
            "apikey": "k2",
            "token": "k3",
            "secret": "k4",
            "password": "k5",
            "passwd": "k6",
            "db_passwd": "k6b",
            "pwd": "k7",
            "user_pwd": "k7b",
            "authorization": "Bearer abc",
            "cookie": "sid=xyz",
            "credential": "cred123",
            "private_key": "PEM",
            "dsn": "postgres://u:p@h/d",
            "database_url": "mysql://u:p@h/d",
            "connection_string": "redis://:p@h",
            "auth_header": "Basic abc",
            "bearer": "xyz",
            "max_tokens": 512,
            "prompt_tokens": 64,
            "completion_tokens": 128,
            "total_tokens": 192,
            "nested": {"note": f"got {google_key} and {https_cred_url}"},
        }
    )
    for secret_key in (
        "api_key",
        "apikey",
        "token",
        "secret",
        "password",
        "passwd",
        "db_passwd",
        "pwd",
        "user_pwd",
        "authorization",
        "cookie",
        "credential",
        "private_key",
        "dsn",
        "database_url",
        "connection_string",
        "auth_header",
        "bearer",
    ):
        assert redacted_dict[secret_key] == REDACTED, f"Key not redacted: {secret_key}"

    assert redacted_dict["max_tokens"] == 512
    assert redacted_dict["prompt_tokens"] == 64
    assert redacted_dict["completion_tokens"] == 128
    assert redacted_dict["total_tokens"] == 192
    assert google_key not in redacted_dict["nested"]["note"]
    assert "HttpsPass55" not in redacted_dict["nested"]["note"]

    # End-to-end job_update persistence check
    with client.websocket_connect(
        "/api/v1/agents/ws",
        headers={"X-Agent-Token": TEST_AGENT_TOKEN},
    ) as ws:
        ws.send_json({"type": "register", "agent_id": "redact-ext-agent"})
        assert ws.receive_json()["type"] == "registered"

        resp = client.post(
            f"/api/v1/projects/{project_id}/execution-jobs",
            json={"setup_plan_id": str(plan.id), "agent_id": "redact-ext-agent"},
        )
        assert resp.status_code == 201
        job_id = resp.json()["id"]
        assert ws.receive_json()["type"] == "execute_job"

        ws.send_json(
            {
                "type": "job_update",
                "job_id": job_id,
                "status": "failed",
                "progress": 50,
                "message": (
                    f"Connect failed: {mysql_url} {redis_url} {https_cred_url} "
                    f"{env_secret} {google_key}"
                ),
                "error": f"Auth error: {ghs_tok} {ghu_tok} {ghr_tok} {env_passwd}",
                "details": {
                    "passwd": "secret-passwd-value",
                    "auth_header": "Bearer hiddenHeaderVal",
                    "max_tokens": 200,
                },
            }
        )
        ws.send_json({"type": "heartbeat", "agent_id": "redact-ext-agent"})
        assert ws.receive_json()["type"] == "heartbeat_ack"

    persisted = client.get(f"/api/v1/execution-jobs/{job_id}").json()
    serialized = str(persisted)
    for leaked in (
        "MysqlPass99",
        "RedisPass88",
        "HttpsPass55",
        "SuperSecretAssign44",
        "PasswdAssign22",
        google_key,
        ghs_tok,
        ghu_tok,
        ghr_tok,
        "secret-passwd-value",
        "hiddenHeaderVal",
    ):
        assert leaked not in serialized, f"Secret leaked in persisted job: {leaked}"
    assert persisted["result"]["details"]["passwd"] == REDACTED
    assert persisted["result"]["details"]["auth_header"] == REDACTED
    assert persisted["result"]["details"]["max_tokens"] == 200
    assert REDACTED in persisted["error_message"]


def test_cancel_and_retry_job_lifecycles(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", TEST_AGENT_TOKEN)
    project_id = _create_project(client)
    server = _seed_server(db_session)
    plan = _seed_setup_plan(db_session, project_id=project_id, server_id=server.id)

    with client.websocket_connect(
        "/api/v1/agents/ws",
        headers={"X-Agent-Token": TEST_AGENT_TOKEN},
    ) as ws:
        ws.send_json({"type": "register", "agent_id": "cancel-agent"})
        assert ws.receive_json()["type"] == "registered"

        resp = client.post(
            f"/api/v1/projects/{project_id}/execution-jobs",
            json={"setup_plan_id": str(plan.id), "agent_id": "cancel-agent"},
        )
        assert resp.status_code == 201
        job_id = resp.json()["id"]
        assert ws.receive_json()["type"] == "execute_job"

        # Active job cannot be retried
        assert client.post(f"/api/v1/execution-jobs/{job_id}/retry").status_code == 409

        # Cancel active job -> sends cancel_job over WS and marks cancelled
        cancel_resp = client.post(f"/api/v1/execution-jobs/{job_id}/cancel")
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "cancelled"
        assert cancel_resp.json()["completed_at"] is not None

        cancel_cmd = ws.receive_json()
        assert cancel_cmd["type"] == "cancel_job"
        assert cancel_cmd["job_id"] == job_id

        # Terminal job cannot be cancelled again
        assert client.post(f"/api/v1/execution-jobs/{job_id}/cancel").status_code == 409

        # Retry cancelled job succeeds while plan remains approved
        retry_resp = client.post(f"/api/v1/execution-jobs/{job_id}/retry")
        assert retry_resp.status_code == 201
        retried_id = retry_resp.json()["id"]
        assert retried_id != job_id
        assert retry_resp.json()["status"] == "agent_connected"
        assert ws.receive_json()["job_id"] == retried_id

        # Mark retried job completed -> cannot retry completed job
        ws.send_json(
            {
                "type": "job_update",
                "job_id": retried_id,
                "status": "completed",
                "progress": 100,
                "message": "Done",
            }
        )
        ws.send_json({"type": "heartbeat", "agent_id": "cancel-agent"})
        assert ws.receive_json()["type"] == "heartbeat_ack"
        assert client.post(f"/api/v1/execution-jobs/{retried_id}/retry").status_code == 409

    # Move plan back to under_review -> retry of cancelled job must be rejected (409)
    plan.status = "under_review"
    plan.approved_at = None
    db_session.add(plan)
    db_session.commit()

    blocked_retry = client.post(f"/api/v1/execution-jobs/{job_id}/retry")
    assert blocked_retry.status_code == 409
    assert "approved" in blocked_retry.json()["error"]["message"].lower()


def test_migration_0005_static_sql_and_schema_parity() -> None:
    assert MIGRATION_0005_PATH.exists()
    assert SCHEMA_SQL_PATH.exists()

    migration_sql = MIGRATION_0005_PATH.read_text(encoding="utf-8")
    schema_sql = SCHEMA_SQL_PATH.read_text(encoding="utf-8")

    def _strip_comments(sql: str) -> str:
        return "\n".join(line.split("--", 1)[0] for line in sql.splitlines())

    mig_body = _strip_comments(migration_sql)
    schema_body = _strip_comments(schema_sql)

    # Balanced quotes and parentheses
    assert mig_body.count("'") % 2 == 0
    assert mig_body.count("(") == mig_body.count(")")
    assert schema_body.count("'") % 2 == 0
    assert schema_body.count("(") == schema_body.count(")")

    required_snippets = (
        "CREATE TABLE IF NOT EXISTS public.local_agents",
        "CREATE TRIGGER trg_local_agents_set_updated_at",
        "EXECUTE FUNCTION public.set_updated_at();",
        "CREATE INDEX IF NOT EXISTS idx_local_agents_status",
        "ALTER TABLE public.local_agents ENABLE ROW LEVEL SECURITY;",
        "CREATE INDEX IF NOT EXISTS idx_execution_jobs_setup_plan_id",
        "CREATE INDEX IF NOT EXISTS idx_execution_jobs_server_id",
        "CREATE INDEX IF NOT EXISTS idx_execution_jobs_agent_id",
        "CONSTRAINT execution_jobs_status_check",
    )
    for snippet in required_snippets:
        if snippet.startswith("CONSTRAINT "):
            assert "execution_jobs_status_check" in mig_body
            assert "execution_jobs_status_check" in schema_body
        else:
            assert snippet in mig_body, f"Missing in 0005 migration: {snippet}"
            assert snippet in schema_body, f"Missing in schema.sql: {snippet}"

    # All 13 statuses present in both SQL files
    for st in (
        "'pending'",
        "'queued'",
        "'agent_connected'",
        "'validating'",
        "'installing'",
        "'configuring'",
        "'verifying'",
        "'completed'",
        "'failed'",
        "'cancelled'",
        "'requires_user_action'",
        "'running'",
        "'succeeded'",
    ):
        assert st in mig_body, f"Missing status {st} in 0005 migration"
        assert st in schema_body, f"Missing status {st} in schema.sql"

    # RLS enabled with zero public policies
    assert not re.search(r"CREATE\s+POLICY", mig_body, re.IGNORECASE)
    assert not re.search(r"USING\s*\(\s*true\s*\)", mig_body, re.IGNORECASE)
    assert not re.search(r"USING\s*\(\s*true\s*\)", schema_body, re.IGNORECASE)
