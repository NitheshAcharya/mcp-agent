"""Phase 10 tests: Supabase Auth enforcement and per-user project isolation."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.core.auth import AuthenticatedUser, get_current_user
from app.db.session import get_db
from app.main import create_app


def test_unauthenticated_requests_rejected_while_health_is_public(sqlite_engine) -> None:
    app = create_app()
    with TestClient(app) as unauth_client:
        health_resp = unauth_client.get("/api/v1/health")
        assert health_resp.status_code == 200

        ai_health_resp = unauth_client.get("/api/v1/ai/health")
        assert ai_health_resp.status_code == 200

        for method, path in (
            ("GET", "/api/v1/projects"),
            ("POST", "/api/v1/projects"),
            ("GET", "/api/v1/activity"),
            ("GET", "/api/v1/jobs"),
            ("GET", "/api/v1/agents/status"),
            ("GET", "/api/v1/mcp/servers"),
            ("GET", "/api/v1/guided-setup/readiness"),
        ):
            resp = unauth_client.request(method, path)
            assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"
            assert resp.json()["error"]["code"] == "unauthorized"


def test_per_user_project_isolation(sqlite_engine) -> None:
    user_a = AuthenticatedUser(
        id=uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"),
        email="alice@example.com",
        full_name="Alice",
    )
    user_b = AuthenticatedUser(
        id=uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"),
        email="bob@example.com",
        full_name="Bob",
    )

    active_user = user_a
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: active_user

    with TestClient(app) as auth_client:
        # User A creates a project
        create_resp = auth_client.post(
            "/api/v1/projects",
            json={
                "name": "Alice Private Project",
                "project_type": "web_app",
                "development_goal": "Build private workspace",
            },
        )
        assert create_resp.status_code == 201
        project_id = create_resp.json()["id"]

        list_a = auth_client.get("/api/v1/projects")
        assert list_a.status_code == 200
        assert len(list_a.json()) == 1
        assert list_a.json()[0]["id"] == project_id

        # Switch to User B: cannot list, get, update, or delete User A's project
        active_user = user_b

        list_b = auth_client.get("/api/v1/projects")
        assert list_b.status_code == 200
        assert list_b.json() == []

        assert auth_client.get(f"/api/v1/projects/{project_id}").status_code == 404
        assert (
            auth_client.patch(
                f"/api/v1/projects/{project_id}",
                json={"name": "Hijacked"},
            ).status_code
            == 404
        )
        assert auth_client.delete(f"/api/v1/projects/{project_id}").status_code == 404
        assert auth_client.get(f"/api/v1/projects/{project_id}/activity").status_code == 404
        assert auth_client.get(f"/api/v1/projects/{project_id}/setup-plans").status_code == 404
        assert auth_client.get(f"/api/v1/projects/{project_id}/agent-tasks").status_code == 404

        # User B's global activity log must not include User A's project activity
        act_b = auth_client.get("/api/v1/activity")
        assert act_b.status_code == 200
        assert act_b.json() == []

        # User A can still access their own project
        active_user = user_a
        assert auth_client.get(f"/api/v1/projects/{project_id}").status_code == 200
        act_a = auth_client.get("/api/v1/activity")
        assert act_a.status_code == 200
        assert len(act_a.json()) == 1
        assert act_a.json()[0]["project_id"] == project_id

    _ = get_db  # keep import reference clean
