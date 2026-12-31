"""Phase 3 API, schema, error handling, and database behavior tests."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import Settings, settings
from app.db.session import reset_database_engine
from app.main import create_app
from app.models.entities import (
    ActivityLog,
    ExecutionJob,
    Installation,
    MCPServer,
    ProjectIntegration,
)

API = "/api/v1"
SECRET_PASSWORD = "super-secret-db-password-xyz"
SECRET_DSN = f"postgresql://postgres:{SECRET_PASSWORD}@db.example.supabase.co:5432/postgres"


def _seed_mcp_servers(db_session: Session) -> dict[str, MCPServer]:
    github = MCPServer(
        name="GitHub MCP",
        description="Inspect repositories, issues, and pull requests.",
        package_name="@modelcontextprotocol/server-github",
        runtime="node",
        transport="stdio",
        source_url="https://github.com/modelcontextprotocol/servers",
        category="Development",
        capabilities=["repos", "issues", "pull_requests"],
        verified_status="verified",
    )
    postgres = MCPServer(
        name="Postgres MCP",
        description="Query and inspect PostgreSQL schemas safely.",
        package_name="@modelcontextprotocol/server-postgres",
        runtime="node",
        transport="stdio",
        source_url="https://github.com/modelcontextprotocol/servers",
        category="Database",
        capabilities=["query", "schema"],
        verified_status="verified",
    )
    figma = MCPServer(
        name="Community Design MCP",
        description="Read Figma frames and tokens for design systems.",
        package_name="community-figma-mcp",
        runtime="python",
        transport="streamable-http",
        source_url="https://example.com/figma-mcp",
        category="Design",
        capabilities=["frames", "tokens"],
        verified_status="community",
    )
    db_session.add_all([github, postgres, figma])
    db_session.commit()
    for srv in (github, postgres, figma):
        db_session.refresh(srv)
    return {"github": github, "postgres": postgres, "figma": figma}


# ---------------------------------------------------------------------------
# 1. Database configuration normalization & masked repr
# ---------------------------------------------------------------------------


def test_database_url_normalization_and_masked_repr() -> None:
    cfg_postgres = Settings(
        _env_file=None,
        database_url=f"postgres://user:{SECRET_PASSWORD}@host:5432/db",
        supabase_anon_key="anon-secret-value",
        supabase_service_role_key="service-secret-value",
    )
    assert cfg_postgres.normalized_database_url == (
        f"postgresql+psycopg://user:{SECRET_PASSWORD}@host:5432/db"
    )
    assert cfg_postgres.is_database_configured is True

    cfg_postgresql = Settings(
        _env_file=None,
        database_url=f"postgresql://user:{SECRET_PASSWORD}@host:5432/db",
    )
    assert cfg_postgresql.normalized_database_url == (
        f"postgresql+psycopg://user:{SECRET_PASSWORD}@host:5432/db"
    )

    cfg_empty = Settings(_env_file=None, database_url="   ")
    assert cfg_empty.normalized_database_url == ""
    assert cfg_empty.is_database_configured is False

    rendered = repr(cfg_postgres)
    assert SECRET_PASSWORD not in rendered
    assert "anon-secret-value" not in rendered
    assert "service-secret-value" not in rendered
    assert "database_url=<configured>" in rendered
    assert "supabase_anon_key=<configured>" in rendered
    assert "supabase_service_role_key=<configured>" in rendered


# ---------------------------------------------------------------------------
# 2. Health check: connected, not_configured, unavailable
# ---------------------------------------------------------------------------


def test_health_check_connected(client: TestClient) -> None:
    response = client.get(f"{API}/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == settings.app_name
    assert body["version"] == settings.app_version
    assert body["environment"] == settings.app_env
    assert body["database"] == {
        "configured": True,
        "status": "connected",
        "message": "Database connection verified.",
    }


def test_health_check_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_database_engine()
    monkeypatch.setattr(settings, "database_url", "")

    app = create_app()
    with TestClient(app) as test_client:
        response = test_client.get(f"{API}/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"]["configured"] is False
    assert body["database"]["status"] == "not_configured"


def test_health_check_unavailable_sanitizes_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reset_database_engine()
    monkeypatch.setattr(settings, "database_url", SECRET_DSN)

    def _boom() -> None:
        raise OperationalError("SELECT 1", {}, Exception(f"connection failed for {SECRET_DSN}"))

    monkeypatch.setattr("app.db.session.get_engine", _boom)

    app = create_app()
    with TestClient(app) as test_client:
        response = test_client.get(f"{API}/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"]["configured"] is True
    assert body["database"]["status"] == "unavailable"
    assert SECRET_PASSWORD not in response.text
    assert SECRET_DSN not in response.text


# ---------------------------------------------------------------------------
# 3. Projects CRUD lifecycle
# ---------------------------------------------------------------------------


def test_project_crud_lifecycle(client: TestClient) -> None:
    create_resp = client.post(
        f"{API}/projects",
        json={
            "name": "  Universal Agent Alpha  ",
            "description": "Phase 3 workspace",
            "project_type": "backend_api",
            "status": "draft",
            "natural_language_prompt": "Connect GitHub and Postgres MCP servers.",
            "development_goal": "Automate API scaffolding.",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    project_id = created["id"]
    assert created["name"] == "Universal Agent Alpha"
    assert created["project_type"] == "backend_api"
    assert created["status"] == "draft"
    assert created["created_at"]
    assert created["updated_at"]

    list_resp = client.get(f"{API}/projects", params={"status": "draft"})
    assert list_resp.status_code == 200
    projects = list_resp.json()
    assert any(p["id"] == project_id for p in projects)

    get_resp = client.get(f"{API}/projects/{project_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == project_id

    patch_resp = client.patch(
        f"{API}/projects/{project_id}",
        json={"name": "  Renamed Workspace  ", "status": "active"},
    )
    assert patch_resp.status_code == 200
    patched = patch_resp.json()
    assert patched["name"] == "Renamed Workspace"
    assert patched["status"] == "active"
    assert patched["project_type"] == "backend_api"

    activity_resp = client.get(f"{API}/projects/{project_id}/activity")
    assert activity_resp.status_code == 200
    events = {item["event_type"] for item in activity_resp.json()}
    assert {"project_created", "project_updated"} <= events
    assert all(isinstance(item["metadata"], dict) for item in activity_resp.json())

    delete_resp = client.delete(f"{API}/projects/{project_id}")
    assert delete_resp.status_code == 204
    assert delete_resp.content == b""

    missing_resp = client.get(f"{API}/projects/{project_id}")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "not_found"


# ---------------------------------------------------------------------------
# 4. Project deletion preserves installations, servers, jobs, activity logs
# ---------------------------------------------------------------------------


def test_project_deletion_cascade_and_preservation_rules(
    client: TestClient,
    db_session: Session,
) -> None:
    servers = _seed_mcp_servers(db_session)
    github = servers["github"]

    project_resp = client.post(
        f"{API}/projects",
        json={"name": "Temp Project", "project_type": "web_app"},
    )
    assert project_resp.status_code == 201
    project_id = uuid.UUID(project_resp.json()["id"])

    integration_resp = client.put(
        f"{API}/projects/{project_id}/integrations/{github.id}",
        json={"enabled": True, "permissions": {"read": True}, "configuration_status": "configured"},
    )
    assert integration_resp.status_code == 200
    integration_id = uuid.UUID(integration_resp.json()["id"])
    installation_id = uuid.UUID(integration_resp.json()["installation_id"])

    job = ExecutionJob(
        project_id=project_id,
        job_type="setup_plan",
        status="succeeded",
        approval_status="approved",
        result={"plan": "ready"},
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)
    job_id = job.id

    delete_resp = client.delete(f"{API}/projects/{project_id}")
    assert delete_resp.status_code == 204

    db_session.expire_all()

    # ProjectIntegration is cascaded away.
    assert db_session.get(ProjectIntegration, integration_id) is None

    # Shared Installation and MCPServer remain intact.
    assert db_session.get(Installation, installation_id) is not None
    assert db_session.get(MCPServer, github.id) is not None

    # ExecutionJob is retained with project_id set to NULL.
    retained_job = db_session.get(ExecutionJob, job_id)
    assert retained_job is not None
    assert retained_job.project_id is None

    # Activity logs (including project_deleted) are retained in DB & global /activity.
    logs = list(db_session.execute(select(ActivityLog)).scalars().all())
    assert any(log.event_type == "project_deleted" and log.project_id is None for log in logs)
    assert any(log.event_type == "project_created" and log.project_id is None for log in logs)

    global_activity = client.get(f"{API}/activity")
    assert global_activity.status_code == 200
    event_types = {entry["event_type"] for entry in global_activity.json()}
    assert "project_deleted" in event_types


# ---------------------------------------------------------------------------
# 5. Validation errors (422) sanitize raw input secrets
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "   ", "natural_language_prompt": SECRET_PASSWORD},
        {"name": "Valid Name", "status": "unknown_status", "description": SECRET_PASSWORD},
        {"name": "Valid Name", "project_type": "invalid_type", "description": SECRET_PASSWORD},
        {"name": "x" * 161, "description": SECRET_PASSWORD},
    ],
)
def test_invalid_project_create_returns_sanitized_422(
    client: TestClient,
    payload: dict[str, str],
) -> None:
    response = client.post(f"{API}/projects", json=payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert isinstance(body["error"]["details"], list)
    for err in body["error"]["details"]:
        assert set(err.keys()) == {"loc", "msg", "type"}
    assert SECRET_PASSWORD not in response.text


def test_invalid_project_update_and_uuid_return_422(client: TestClient) -> None:
    bad_uuid_resp = client.get(f"{API}/projects/not-a-valid-uuid")
    assert bad_uuid_resp.status_code == 422
    assert bad_uuid_resp.json()["error"]["code"] == "validation_error"

    created = client.post(f"{API}/projects", json={"name": "Check Update"})
    project_id = created.json()["id"]

    blank_patch = client.patch(f"{API}/projects/{project_id}", json={"name": "   "})
    assert blank_patch.status_code == 422
    assert blank_patch.json()["error"]["code"] == "validation_error"

    null_patch = client.patch(f"{API}/projects/{project_id}", json={"name": None})
    assert null_patch.status_code == 422
    assert null_patch.json()["error"]["code"] == "validation_error"

    bad_limit = client.get(f"{API}/projects", params={"limit": 500})
    assert bad_limit.status_code == 422
    assert bad_limit.json()["error"]["code"] == "validation_error"

    bad_offset = client.get(f"{API}/projects", params={"offset": -1})
    assert bad_offset.status_code == 422
    assert bad_offset.json()["error"]["code"] == "validation_error"


# ---------------------------------------------------------------------------
# 6. Unknown project ID returns 404 everywhere
# ---------------------------------------------------------------------------


def test_unknown_project_id_returns_404(client: TestClient, db_session: Session) -> None:
    servers = _seed_mcp_servers(db_session)
    unknown_id = uuid.uuid4()

    for response in (
        client.get(f"{API}/projects/{unknown_id}"),
        client.patch(f"{API}/projects/{unknown_id}", json={"name": "Ghost"}),
        client.delete(f"{API}/projects/{unknown_id}"),
        client.get(f"{API}/projects/{unknown_id}/activity"),
        client.get(f"{API}/projects/{unknown_id}/integrations"),
        client.put(
            f"{API}/projects/{unknown_id}/integrations/{servers['github'].id}",
            json={"enabled": True},
        ),
        client.patch(
            f"{API}/projects/{unknown_id}/integrations/{uuid.uuid4()}",
            json={"enabled": False},
        ),
    ):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"


# ---------------------------------------------------------------------------
# 7. MCP server listing, filtering, detail, and 404
# ---------------------------------------------------------------------------


def test_mcp_servers_list_filter_and_get(client: TestClient, db_session: Session) -> None:
    servers = _seed_mcp_servers(db_session)

    all_resp = client.get(f"{API}/mcp-servers")
    assert all_resp.status_code == 200
    assert len(all_resp.json()) == 3

    cat_resp = client.get(f"{API}/mcp-servers", params={"category": "Database"})
    assert cat_resp.status_code == 200
    assert [s["name"] for s in cat_resp.json()] == ["Postgres MCP"]

    ver_resp = client.get(f"{API}/mcp-servers", params={"verified_status": "community"})
    assert ver_resp.status_code == 200
    assert [s["name"] for s in ver_resp.json()] == ["Community Design MCP"]

    search_resp = client.get(f"{API}/mcp-servers", params={"search": "github"})
    assert search_resp.status_code == 200
    assert [s["id"] for s in search_resp.json()] == [str(servers["github"].id)]

    detail_resp = client.get(f"{API}/mcp-servers/{servers['postgres'].id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["package_name"] == "@modelcontextprotocol/server-postgres"

    missing_resp = client.get(f"{API}/mcp-servers/{uuid.uuid4()}")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "not_found"


# ---------------------------------------------------------------------------
# 8. Project integration upsert, list, PATCH, and activity logs
# ---------------------------------------------------------------------------


def test_project_integrations_upsert_list_patch_and_activity(
    client: TestClient,
    db_session: Session,
) -> None:
    servers = _seed_mcp_servers(db_session)
    github = servers["github"]

    project_id = client.post(f"{API}/projects", json={"name": "Integrations Lab"}).json()["id"]

    upsert_resp = client.put(
        f"{API}/projects/{project_id}/integrations/{github.id}",
        json={
            "enabled": True,
            "permissions": {"repo": "read"},
            "configuration_status": "pending",
            "device_id": "workstation-1",
        },
    )
    assert upsert_resp.status_code == 200
    created = upsert_resp.json()
    integration_id = created["id"]
    assert created["enabled"] is True
    assert created["permissions"] == {"repo": "read"}
    assert created["configuration_status"] == "pending"
    assert created["installation"]["device_id"] == "workstation-1"
    assert created["installation"]["server"]["id"] == str(github.id)

    # Re-upsert updates the existing integration instead of duplicating it.
    upsert_again = client.put(
        f"{API}/projects/{project_id}/integrations/{github.id}",
        json={
            "enabled": True,
            "permissions": {"repo": "write"},
            "configuration_status": "configured",
            "device_id": "workstation-1",
        },
    )
    assert upsert_again.status_code == 200
    assert upsert_again.json()["id"] == integration_id
    assert upsert_again.json()["permissions"] == {"repo": "write"}
    assert upsert_again.json()["configuration_status"] == "configured"

    list_resp = client.get(f"{API}/projects/{project_id}/integrations")
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 1
    assert items[0]["id"] == integration_id

    patch_resp = client.patch(
        f"{API}/projects/{project_id}/integrations/{integration_id}",
        json={"enabled": False},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["enabled"] is False
    assert patch_resp.json()["configuration_status"] == "configured"

    activity_resp = client.get(f"{API}/projects/{project_id}/activity")
    assert activity_resp.status_code == 200
    event_types = {entry["event_type"] for entry in activity_resp.json()}
    assert {
        "project_created",
        "integration_created",
        "integration_updated",
        "integration_toggled",
    } <= event_types

    unknown_integration = client.patch(
        f"{API}/projects/{project_id}/integrations/{uuid.uuid4()}",
        json={"enabled": True},
    )
    assert unknown_integration.status_code == 404
    assert unknown_integration.json()["error"]["code"] == "not_found"


# ---------------------------------------------------------------------------
# 9. Jobs listing and detail (read-only) + 404
# ---------------------------------------------------------------------------


def test_jobs_read_only_list_get_and_404(client: TestClient, db_session: Session) -> None:
    project_id = uuid.UUID(
        client.post(f"{API}/projects", json={"name": "Jobs Project"}).json()["id"]
    )
    job = ExecutionJob(
        project_id=project_id,
        job_type="mcp_discovery",
        status="queued",
        approval_status="pending",
        result={"candidates": 3},
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    list_resp = client.get(
        f"{API}/jobs",
        params={"project_id": str(project_id), "status": "queued"},
    )
    assert list_resp.status_code == 200
    jobs = list_resp.json()
    assert len(jobs) == 1
    assert jobs[0]["id"] == str(job.id)
    assert jobs[0]["result"] == {"candidates": 3}

    get_resp = client.get(f"{API}/jobs/{job.id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["job_type"] == "mcp_discovery"

    missing_resp = client.get(f"{API}/jobs/{uuid.uuid4()}")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "not_found"

    # Confirm no job execution endpoint is exposed.
    post_resp = client.post(f"{API}/jobs", json={"job_type": "installation"})
    assert post_resp.status_code == 405
    assert post_resp.json()["error"]["code"] == "http_error"


# ---------------------------------------------------------------------------
# 10. Database OperationalError returns sanitized 503 database_unavailable
# ---------------------------------------------------------------------------


def test_operational_error_returns_sanitized_503(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fail_execute(*_args: object, **_kwargs: object) -> None:
        raise OperationalError(
            "SELECT * FROM projects",
            {},
            Exception(f"password authentication failed for {SECRET_DSN}"),
        )

    monkeypatch.setattr(Session, "execute", _fail_execute)

    response = client.get(f"{API}/projects")
    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "database_unavailable"
    assert SECRET_PASSWORD not in response.text
    assert SECRET_DSN not in response.text


# ---------------------------------------------------------------------------
# 11. Unconfigured database returns 503 database_not_configured
# ---------------------------------------------------------------------------


def test_unconfigured_database_returns_503(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.auth import get_current_user
    from tests.conftest import TEST_USER

    reset_database_engine()
    monkeypatch.setattr(settings, "database_url", "")

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: TEST_USER
    with TestClient(app) as test_client:
        for path in (
            f"{API}/projects",
            f"{API}/mcp-servers",
            f"{API}/jobs",
            f"{API}/activity",
        ):
            response = test_client.get(path)
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "database_not_configured"
