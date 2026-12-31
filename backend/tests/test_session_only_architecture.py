"""Tests verifying session-only in-memory storage, session isolation, and Local Agent auth."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import settings
from app.main import create_app
from app.storage.memory_store import reset_memory_store


def test_new_session_starts_with_empty_projects(client: TestClient) -> None:
    res = client.get("/api/v1/projects", headers={"X-Session-Id": "brand-new-session"})
    assert res.status_code == 200
    assert res.json() == []


def test_temporary_project_available_within_same_session(client: TestClient) -> None:
    headers = {"X-Session-Id": "session-alpha"}
    create_res = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Alpha Workspace", "description": "Temp session project"},
    )
    assert create_res.status_code == 201
    project_id = create_res.json()["id"]

    list_res = client.get("/api/v1/projects", headers=headers)
    assert list_res.status_code == 200
    assert [p["id"] for p in list_res.json()] == [project_id]

    get_res = client.get(f"/api/v1/projects/{project_id}", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["name"] == "Alpha Workspace"


def test_fresh_session_cannot_access_previous_session_data(client: TestClient) -> None:
    session_a = {"X-Session-Id": "session-a"}
    session_b = {"X-Session-Id": "session-b"}

    create_res = client.post(
        "/api/v1/projects",
        headers=session_a,
        json={"name": "Private Session A Project"},
    )
    assert create_res.status_code == 201
    project_id = create_res.json()["id"]

    # Session B sees an empty workspace and receives 404 for Session A's project ID
    assert client.get("/api/v1/projects", headers=session_b).json() == []
    assert client.get(f"/api/v1/projects/{project_id}", headers=session_b).status_code == 404

    # Request without X-Session-Id gets an ephemeral session and cannot see Session A
    app = create_app()
    with TestClient(app) as unheadered_client:
        assert unheadered_client.get("/api/v1/projects").json() == []
        assert unheadered_client.get(f"/api/v1/projects/{project_id}").status_code == 404


def test_backend_restart_clears_in_memory_data(client: TestClient) -> None:
    headers = {"X-Session-Id": "session-before-restart"}
    create_res = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Before Restart"},
    )
    assert create_res.status_code == 201
    assert len(client.get("/api/v1/projects", headers=headers).json()) == 1

    # Simulate backend process restart
    reset_memory_store(seed_catalog=True)

    assert client.get("/api/v1/projects", headers=headers).json() == []


def test_unauthorized_local_agent_connection_rejected(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", "valid-agent-secret")

    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
        "/api/v1/agents/ws",
        headers={"x-agent-token": "invalid-agent-secret"},
    ):
        pass

    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/v1/agents/ws"):
        pass


def test_analyze_request_normalizes_blank_and_alias_provider(client: TestClient) -> None:
    from app.ai.schemas.analysis import ProjectAnalyzeRequest

    req_blank = ProjectAnalyzeRequest(prompt="Build a dashboard", provider="", model="  ")
    assert req_blank.provider is None
    assert req_blank.model is None

    req_groq = ProjectAnalyzeRequest(prompt="Build a dashboard", provider="GROQ")
    assert req_groq.provider == "openai"

    create_res = client.post(
        "/api/v1/projects",
        json={"name": "Analyze 422 Check"},
    )
    assert create_res.status_code == 201
    project_id = create_res.json()["id"]

    # Empty prompt still returns structured 422 validation_error with details
    bad_res = client.post(
        f"/api/v1/projects/{project_id}/analyze",
        json={"prompt": "   "},
    )
    assert bad_res.status_code == 422
    body = bad_res.json()
    assert body["error"]["code"] == "validation_error"
    assert isinstance(body["error"]["details"], list) and len(body["error"]["details"]) >= 1

