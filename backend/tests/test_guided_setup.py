"""Tests for beginner-friendly Guided Setup & Intelligent Automation."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.providers.base import (
    AIProvider,
    ProviderGenerationResult,
    ProviderHealth,
    ProviderModelInfo,
)
from app.ai.services.analysis_service import AnalysisService
from app.api.v1.guided_setup import get_guided_setup_service
from app.models.entities import LocalAgent, MCPServer
from app.modules.mcp_discovery.registry_client import MCPRegistryClient
from app.schemas.mcp_health import (
    CredentialRequirementStatus,
    McpCredentialsStatusResponse,
    McpServerHealthResponse,
    McpToolRead,
    McpToolsListResponse,
)
from app.services.discovery_service import DiscoveryService
from app.services.guided_setup_service import GuidedSetupService


class _ReadyMockAI(AIProvider):
    provider_id = "openai"
    provider_type = "cloud"
    display_name = "OpenAI Mock"
    default_model = "gpt-4o-mini"

    def check_health(self) -> ProviderHealth:
        return ProviderHealth(
            provider="openai",
            display_name="OpenAI Mock",
            provider_type="cloud",
            configured=True,
            available=True,
            status="ready",
            default_model="gpt-4o-mini",
            message="Ready",
            models_count=1,
        )

    def list_models(self) -> list[ProviderModelInfo]:
        return [ProviderModelInfo(id="gpt-4o-mini", name="gpt-4o-mini", provider="openai")]

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        timeout: float | None = None,
        **kwargs: Any,
    ) -> ProviderGenerationResult:
        _ = (system_prompt, user_prompt, timeout, kwargs)
        return ProviderGenerationResult(
            provider="openai",
            model_name=model or self.default_model,
            content=json.dumps(
                {
                    "project_summary": "Connect GitHub and analyze repositories using AI.",
                    "project_type": "web_application",
                    "technologies": ["GitHub"],
                    "required_capabilities": ["source_code_management"],
                    "integration_categories": ["development"],
                    "complexity": "low",
                    "missing_information": [],
                    "assumptions": [],
                    "analysis_status": "completed",
                }
            ),
        )


def _seed_github_server(db_session: Session) -> MCPServer:
    server = MCPServer(
        id=uuid.uuid4(),
        name="github-mcp",
        title="GitHub",
        description="Analyze repositories, pull requests, and issues on GitHub.",
        package_name="@modelcontextprotocol/server-github",
        runtime="node",
        transport="stdio",
        source_url="https://github.com/modelcontextprotocol/servers",
        repository_url="https://github.com/modelcontextprotocol/servers",
        documentation_url="https://modelcontextprotocol.io",
        version="1.0.0",
        category="Development",
        capabilities=["source_code_management", "repository_management"],
        verified_status="verified",
        registry_identifier="io.github/github-mcp",
        registry_source="catalog",
        install_metadata={
            "recommended_method": "npm",
            "packages": [{"registry_type": "npm", "identifier": "@modelcontextprotocol/server-github"}],
            "required_env_vars": [{"name": "GITHUB_PERSONAL_ACCESS_TOKEN", "required": True}],
        },
    )
    db_session.add(server)
    db_session.commit()
    db_session.refresh(server)
    return server


def test_guided_readiness_and_full_flow(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = _seed_github_server(db_session)

    # Seed an online Local Agent with Node/npm & keyring
    agent = LocalAgent(
        id="local-agent-test",
        name="My Computer",
        status="online",
        agent_version="0.1.0",
        os_info="Windows 11",
        capabilities={
            "runtimes": {"node": True, "npm": True, "npx": True, "python": True},
            "keyring_available": True,
            "default_target_client": "claude_desktop",
        },
        last_heartbeat_at=datetime.now(UTC),
        connected_at=datetime.now(UTC),
    )
    db_session.add(agent)
    db_session.commit()

    # Fake online WebSocket presence + runtime service
    from app.services import guided_setup_service as gss_mod

    monkeypatch.setattr(gss_mod.agent_hub, "is_connected", lambda agent_id: agent_id == "local-agent-test")

    fake_runtime = MagicMock()
    fake_runtime.get_credentials_status = AsyncMock(
        return_value=McpCredentialsStatusResponse(
            server_id=server.id,
            server_key="io.github/github-mcp",
            agent_connected=True,
            requirements=[
                CredentialRequirementStatus(
                    name="GITHUB_PERSONAL_ACCESS_TOKEN",
                    required=True,
                    present=True,
                    backend="keyring",
                )
            ],
            missing_credentials=[],
        )
    )
    fake_runtime.update_credential = AsyncMock(
        return_value=McpCredentialsStatusResponse(
            server_id=server.id,
            server_key="io.github/github-mcp",
            agent_connected=True,
            requirements=[],
            missing_credentials=[],
        )
    )
    fake_runtime.trigger_health_check = AsyncMock(
        return_value=McpServerHealthResponse(
            server_id=server.id,
            installation_id=uuid.uuid4(),
            installation_status="installed",
            connection_status="connected",
            health_message="Healthy",
            tools_count=2,
            history=[],
        )
    )
    fake_runtime.discover_tools = AsyncMock(
        return_value=McpToolsListResponse(
            server_id=server.id,
            server_name="github-mcp",
            tools_count=2,
            tools=[
                McpToolRead(
                    id=uuid.uuid4(),
                    server_id=server.id,
                    tool_name="list_repos",
                    description="List repositories",
                    input_schema={"type": "object"},
                    discovery_status="discovered",
                    discovered_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                ),
                McpToolRead(
                    id=uuid.uuid4(),
                    server_id=server.id,
                    tool_name="get_issue",
                    description="Get issue",
                    input_schema={"type": "object"},
                    discovery_status="discovered",
                    discovered_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                ),
            ],
        )
    )

    mock_ai = _ReadyMockAI()
    analysis_svc = AnalysisService(providers_factory=lambda: [mock_ai], provider_resolver=lambda _: mock_ai)
    registry_client = MagicMock(spec=MCPRegistryClient)
    registry_client.discover_for_analysis.return_value = ([], ["github"], [])
    discovery_svc = DiscoveryService(registry_client=registry_client)

    guided_svc = GuidedSetupService(
        analysis_service=analysis_svc,
        discovery_service=discovery_svc,
        runtime_service=fake_runtime,
    )

    client.app.dependency_overrides[get_guided_setup_service] = lambda: guided_svc
    try:
        # Step 1 -> 2: Natural-language start
        start_res = client.post(
            "/api/v1/guided-setup/start",
            json={"goal": "I want to connect GitHub and analyse repositories using AI."},
        )
        assert start_res.status_code == 200, start_res.text
        start_data = start_res.json()
        project_id = start_data["project"]["id"]
        assert start_data["plain_english_understanding"]
        assert len(start_data["recommendations"]) >= 1
        assert start_data["recommendations"][0]["is_recommended_pick"] is True

        # Step 3 -> 4: Prepare integration (already_configured=True for saved keyring token!)
        prep_res = client.post(
            "/api/v1/guided-setup/prepare",
            json={"project_id": project_id, "server_id": str(server.id)},
        )
        assert prep_res.status_code == 200, prep_res.text
        prep_data = prep_res.json()
        assert prep_data["prerequisites_ok"] is True
        assert prep_data["already_satisfied_count"] >= 1
        token_field = next(
            f for f in prep_data["required_inputs"] if f["key"] == "GITHUB_PERSONAL_ACCESS_TOKEN"
        )
        assert token_field["already_configured"] is True

        # Step 5: Reject unapproved install
        unapproved_res = client.post(
            "/api/v1/guided-setup/install",
            json={
                "project_id": project_id,
                "plan_id": prep_data["plan"]["id"],
                "approved": False,
            },
        )
        assert unapproved_res.status_code == 400

        # Approve & install (mock WS dispatch so no real WS socket needed)
        monkeypatch.setattr(gss_mod.agent_hub, "select_agent", lambda _: "local-agent-test")
        monkeypatch.setattr(gss_mod.agent_hub, "dispatch_job", AsyncMock(return_value=True))
        install_res = client.post(
            "/api/v1/guided-setup/install",
            json={
                "project_id": project_id,
                "plan_id": prep_data["plan"]["id"],
                "credentials": {"GITHUB_PERSONAL_ACCESS_TOKEN": "ghp_test123456789"},
                "approved": True,
            },
        )
        assert install_res.status_code == 200, install_res.text
        install_data = install_res.json()
        assert install_data["credentials_saved"] == ["GITHUB_PERSONAL_ACCESS_TOKEN"]
        job_id = install_data["job"]["id"]

        # Simulate job completion and verify auto health check + tool discovery
        from app.models.entities import ExecutionJob

        job_row = db_session.get(ExecutionJob, uuid.UUID(job_id))
        assert job_row is not None
        job_row.status = "completed"
        job_row.progress_pct = 100
        db_session.commit()

        status_res = client.get(f"/api/v1/guided-setup/status/{job_id}")
        assert status_res.status_code == 200, status_res.text
        status_data = status_res.json()
        assert status_data["stage"] == "ready"
        assert status_data["tools_discovered_count"] == 2
        assert status_data["health_status"] == "connected"
    finally:
        client.app.dependency_overrides.pop(get_guided_setup_service, None)


def test_guided_status_failed_returns_recovery_hints(
    client: TestClient,
    db_session: Session,
) -> None:
    from app.models.entities import ExecutionJob, Project
    from tests.conftest import TEST_USER_ID

    project = Project(name="Recovery Demo", description="Demo", user_id=TEST_USER_ID)
    db_session.add(project)
    db_session.flush()

    job = ExecutionJob(
        id=uuid.uuid4(),
        project_id=project.id,
        job_type="installation",
        status="failed",
        approval_status="approved",
        error_message="npm command failed: node not found in PATH",
        result={},
    )
    db_session.add(job)
    db_session.commit()

    res = client.get(f"/api/v1/guided-setup/status/{job.id}?finalize=false")
    assert res.status_code == 200
    data = res.json()
    assert data["stage"] == "failed"
    assert any(h["action_type"] == "install_runtime" for h in data["recovery_hints"])
