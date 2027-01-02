"""Regression tests for native Groq/Gemini support, validation, and DB contracts."""

from __future__ import annotations

import json
import threading
import time
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.ai.providers.base import ProviderGenerationResult
from app.ai.providers.gemini_provider import GeminiProvider
from app.ai.providers.groq_provider import GroqProvider
from app.ai.providers.registry import (
    build_provider,
    list_providers,
    resolve_provider_id,
)
from app.ai.schemas.analysis import ProjectAnalyzeRequest
from app.ai.services.analysis_service import AnalysisService, get_analysis_service
from app.core.config import Settings, settings
from app.main import create_app
from app.models.entities import AgentTaskStep, MCPServer, ProjectAnalysis, SetupPlan
from app.modules.mcp_discovery.schemas import DiscoveredServer
from app.schemas.discovery import DiscoverProjectRequest
from app.services import repositories
from app.services.discovery_service import DiscoveryService

API = "/api/v1"

VALID_ANALYSIS_JSON = json.dumps(
    {
        "project_summary": "A project that manages repositories and issue tracking.",
        "project_type": "automation",
        "technologies": ["GitHub"],
        "required_capabilities": ["source_code_management"],
        "integration_categories": ["development"],
        "complexity": "medium",
        "missing_information": ["Target repository"],
        "assumptions": ["Uses GitHub repositories."],
        "analysis_status": "partial",
    }
)


def _sample_response() -> Any:
    return SimpleNamespace(
        model="test-model",
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=VALID_ANALYSIS_JSON)
            )
        ],
    )


class _RecordingProvider:
    def __init__(self, provider_id: str) -> None:
        self.provider_id = provider_id
        self.calls: list[dict[str, Any]] = []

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
        return ProviderGenerationResult(
            content=VALID_ANALYSIS_JSON,
            provider=self.provider_id,
            model_name=model or f"{self.provider_id}-default",
        )


def test_registry_registers_native_groq_and_gemini_without_alias() -> None:
    provider_ids = {provider.provider_id for provider in list_providers()}
    assert {"ollama", "openai", "groq", "gemini"}.issubset(provider_ids)
    assert resolve_provider_id("groq") == "groq"
    assert resolve_provider_id("gemini") == "gemini"
    assert isinstance(build_provider("groq"), GroqProvider)
    assert isinstance(build_provider("gemini"), GeminiProvider)
    assert type(build_provider("groq")) is not type(build_provider("gemini"))


def test_groq_and_gemini_configuration_defaults() -> None:
    cfg = Settings(_env_file=None)
    assert cfg.ai_default_provider == "ollama"
    assert cfg.groq_base_url == "https://api.groq.com/openai/v1"
    assert cfg.groq_default_model == "llama-3.3-70b-versatile"
    assert cfg.gemini_base_url == "https://generativelanguage.googleapis.com/v1beta/openai/"
    assert cfg.gemini_default_model == "gemini-2.5-flash"


def test_groq_provider_uses_native_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", "gsk_test_native_key")
    monkeypatch.setattr(settings, "groq_base_url", "https://api.groq.com/openai/v1")
    monkeypatch.setattr(settings, "groq_default_model", "llama-3.3-70b-versatile")
    monkeypatch.setattr(settings, "openai_api_key", "sk-should-not-be-used")
    provider = GroqProvider()
    assert provider.provider_id == "groq"
    assert provider.api_key == "gsk_test_native_key"
    assert provider.base_url == "https://api.groq.com/openai/v1"
    assert provider.default_model == "llama-3.3-70b-versatile"
    health = provider.check_health()
    assert health.status == "ready"
    assert health.provider == "groq"
    assert health.display_name == "Groq"


def test_gemini_provider_uses_native_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", "AIza-test-key")
    monkeypatch.setattr(
        settings,
        "gemini_base_url",
        "https://generativelanguage.googleapis.com/v1beta/openai/",
    )
    monkeypatch.setattr(settings, "gemini_default_model", "gemini-2.5-flash")
    provider = GeminiProvider()
    assert provider.provider_id == "gemini"
    assert provider.api_key == "AIza-test-key"
    assert provider.base_url == (
        "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    assert provider.default_model == "gemini-2.5-flash"
    health = provider.check_health()
    assert health.status == "ready"
    assert health.display_name == "Google Gemini"


def test_groq_and_gemini_missing_keys_are_reported() -> None:
    groq = GroqProvider(api_key="")
    assert groq.check_health().status == "not_configured"
    assert "GROQ_API_KEY" in groq.check_health().message

    gemini = GeminiProvider(api_key="")
    assert gemini.check_health().status == "not_configured"
    assert "GEMINI_API_KEY" in gemini.check_health().message


def test_groq_generate_json_uses_injected_client_and_native_default_model() -> None:
    captured: dict[str, Any] = {}

    def _create(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return _sample_response()

    class _Client:
        def __init__(self) -> None:
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=_create)
            )

    client = _Client()
    provider = GroqProvider(
        api_key="gsk-test-key",
        default_model="llama-3.3-70b-versatile",
        client=client,
    )
    result = provider.generate_json("system", "user")
    assert result.provider == "groq"
    assert result.model_name == "test-model"
    assert captured["model"] == "llama-3.3-70b-versatile"
    assert captured["response_format"] == {"type": "json_object"}


def test_project_analyze_request_preserves_native_provider_ids() -> None:
    groq_request = ProjectAnalyzeRequest(prompt="Build a tool", provider="groq")
    gemini_request = ProjectAnalyzeRequest(prompt="Build a tool", provider="gemini")
    assert groq_request.provider == "groq"
    assert gemini_request.provider == "gemini"

    with pytest.raises(ValidationError):
        ProjectAnalyzeRequest(prompt="   ", provider="groq")
    with pytest.raises(ValidationError):
        ProjectAnalyzeRequest(prompt="a" * 4001, provider="gemini")
    with pytest.raises(ValidationError):
        ProjectAnalyzeRequest(prompt="Build a tool", provider="anthropic")


@pytest.mark.parametrize("provider_id", ["groq", "gemini"])
def test_analyze_api_routes_to_requested_native_provider_and_persists(
    sqlite_engine: Engine,
    provider_id: str,
) -> None:
    resolved: list[str | None] = []
    stub = _RecordingProvider(provider_id)

    def _resolve(requested: str | None) -> Any:
        resolved.append(requested)
        return stub

    service = AnalysisService(provider_resolver=_resolve)
    app = create_app()
    app.dependency_overrides[get_analysis_service] = lambda: service

    with TestClient(app) as client:
        created = client.post(
            f"{API}/projects",
            json={
                "name": f"{provider_id} project",
                "project_type": "automation",
                "natural_language_prompt": "Build a repository manager",
            },
        )
        assert created.status_code == 201
        project_id = created.json()["id"]

        resp = client.post(
            f"{API}/projects/{project_id}/analyze",
            json={
                "prompt": "Build a repository manager",
                "provider": provider_id,
            },
        )

    assert resp.status_code == 201
    body = resp.json()
    assert resolved == [provider_id]
    assert body["provider"] == provider_id
    assert body["model_name"] == f"{provider_id}-default"
    assert stub.calls and stub.calls[0]["model"] is None

    with Session(sqlite_engine) as fresh_db:
        row = fresh_db.execute(
            select(ProjectAnalysis).where(
                ProjectAnalysis.project_id == uuid.UUID(project_id)
            )
        ).scalar_one()
        assert row.provider == provider_id


def _seed_project(db: Session, name: str = "Contract Project") -> uuid.UUID:
    project = repositories.create_project(db, {"name": name, "project_type": "automation"})
    return project.id


def _seed_server(db: Session) -> MCPServer:
    server = repositories.upsert_discovered_mcp_server(
        db,
        {
            "name": "github",
            "title": "GitHub",
            "package_name": "@modelcontextprotocol/server-github",
            "runtime": "node",
            "transport": "stdio",
            "category": "Development",
            "verified_status": "verified",
            "capabilities": ["source_code_management"],
            "install_metadata": {
                "recommended_method": "npm",
                "packages": [
                    {
                        "registry_type": "npm",
                        "identifier": "@modelcontextprotocol/server-github",
                    }
                ],
            },
        },
    )
    db.commit()
    return server


def test_get_or_create_installation_uses_server_id_keyword_contract(
    db_session: Session,
) -> None:
    server = _seed_server(db_session)
    installation = repositories.get_or_create_installation(
        db_session, server.id, device_id="local-dev"
    )
    db_session.commit()

    assert installation.server_id == server.id
    same = repositories.get_or_create_installation(
        db_session, server.id, device_id="local-dev"
    )
    assert same.id == installation.id


def test_save_setup_plan_edit_accepts_setup_complexity(
    db_session: Session,
) -> None:
    project_id = _seed_project(db_session)
    server = _seed_server(db_session)
    plan = SetupPlan(
        project_id=project_id,
        server_id=server.id,
        status="draft",
        setup_complexity="medium",
        installation_method="npm",
        plan_data={"summary": "Initial"},
        user_config={},
    )
    db_session.add(plan)
    db_session.commit()
    db_session.refresh(plan)

    saved = repositories.save_setup_plan_edit(
        db_session,
        plan.id,
        plan_data={"summary": "Edited"},
        user_config={"command": "echo ok"},
        status="draft",
        setup_complexity="high",
        history_entry={"action": "edited", "status": "draft", "notes": "unit"},
    )

    assert saved.setup_complexity == "high"
    assert saved.plan_data == {"summary": "Edited"}
    assert saved.user_config == {"command": "echo ok"}
    assert any(entry.get("action") == "edited" for entry in saved.approval_history)


def test_create_agent_task_run_accepts_steps_sequence(
    db_session: Session,
) -> None:
    project_id = _seed_project(db_session)
    run = repositories.create_agent_task_run(
        db_session,
        project_id=project_id,
        user_task="List open issues",
        status="pending",
        provider="groq",
        model_name="llama-3.3-70b-versatile",
        plan_summary="Check repository issues.",
        execution_plan={"steps": []},
        approval_status="not_required",
        steps=[
            {
                "step_index": 1,
                "title": "List issues",
                "step_type": "tool_call",
                "tool_name": "list_issues",
                "arguments": {"repo": "example/repo"},
                "depends_on": [],
                "operation_category": "read_only",
                "requires_approval": False,
                "approval_status": "not_required",
                "status": "pending",
            }
        ],
    )
    db_session.commit()

    steps = list(
        db_session.execute(
            select(AgentTaskStep).where(AgentTaskStep.run_id == run.id)
        ).scalars()
    )
    assert len(steps) == 1
    assert steps[0].tool_name == "list_issues"
    assert steps[0].step_index == 1


def test_discovery_service_accepts_discovered_server_models(
    db_session: Session,
) -> None:
    project_id = _seed_project(db_session, name="Discovery Model Project")
    analysis = ProjectAnalysis(
        project_id=project_id,
        provider="groq",
        model_name="llama-3.3-70b-versatile",
        analysis={
            "project_summary": "Manage GitHub repositories.",
            "project_type": "automation",
            "technologies": ["GitHub"],
            "required_capabilities": ["source_code_management"],
            "integration_categories": ["development"],
            "complexity": "low",
            "missing_information": [],
            "assumptions": [],
            "analysis_status": "completed",
        },
    )
    db_session.add(analysis)
    db_session.commit()

    discovered = DiscoveredServer(
        registry_identifier="io.github.example/github-model-mcp",
        name="GitHub Model MCP",
        description="Manage GitHub repositories.",
        package_name="@example/github-model-mcp",
        runtime="node",
        transport="stdio",
        category="Development",
        capabilities=["source_code_management"],
    )

    class _FakeRegistry:
        def discover_for_analysis(
            self, _analysis: dict[str, Any]
        ) -> tuple[list[DiscoveredServer], list[str], list[str]]:
            return [discovered], ["github"], []

    service = DiscoveryService(registry_client=_FakeRegistry())  # type: ignore[arg-type]
    result = service.discover_and_recommend(
        db_session,
        project_id,
        DiscoverProjectRequest(use_registry=True, include_catalog=False, max_results=5),
    )

    assert result.persisted_servers_count == 1
    stored = db_session.execute(
        select(MCPServer).where(
            MCPServer.registry_identifier == "io.github.example/github-model-mcp"
        )
    ).scalar_one()
    assert stored.package_name == "@example/github-model-mcp"


def test_agent_websocket_persistence_does_not_block_http_event_loop(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = "nonblocking-test-token"
    monkeypatch.setattr(settings, "local_agent_token", token)
    original_update = repositories.update_local_agent_heartbeat
    write_started = threading.Event()

    def _slow_update(db: Session, agent_id: str, *, heartbeat_at: Any = None) -> Any:
        write_started.set()
        time.sleep(0.5)
        return original_update(db, agent_id, heartbeat_at=heartbeat_at)

    monkeypatch.setattr(repositories, "update_local_agent_heartbeat", _slow_update)

    with client.websocket_connect(
        f"{API}/agents/ws", headers={"X-Agent-Token": token}
    ) as ws:
        ws.send_json(
            {
                "type": "register",
                "agent_id": "nonblocking-agent",
                "agent_name": "Nonblocking Agent",
                "agent_version": "0.1.0",
                "capabilities": {},
            }
        )
        assert ws.receive_json()["type"] == "registered"

        ws.send_json({"type": "heartbeat", "agent_id": "nonblocking-agent"})
        assert write_started.wait(timeout=3.0)

        started_at = time.perf_counter()
        health = client.get(f"{API}/health")
        elapsed = time.perf_counter() - started_at

        assert health.status_code == 200
        assert elapsed < 0.3, f"HTTP health check blocked for {elapsed:.3f}s"
        assert ws.receive_json()["type"] == "heartbeat_ack"

    db_session.expire_all()
    stored = repositories.get_local_agent(db_session, "nonblocking-agent")
    assert stored is not None
    assert stored.last_heartbeat_at is not None


def test_cors_allows_vercel_deployments_and_local_origins(client: TestClient) -> None:
    for origin in (
        "https://universal-mcp-agent.vercel.app",
        "https://feature-branch-team.vercel.app",
        "http://localhost:5173",
    ):
        response = client.options(
            f"{API}/health",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == origin

    blocked = client.options(
        f"{API}/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert blocked.status_code == 400
    assert "access-control-allow-origin" not in blocked.headers


def test_root_health_alias_supports_platform_health_checks(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] in {"ok", "degraded"}
    assert payload["service"]
    assert "database" in payload


def test_agents_status_disables_http_caching(client: TestClient) -> None:
    response = client.get(f"{API}/agents/status")
    assert response.status_code == 200
    assert response.headers.get("cache-control") == "no-store"
