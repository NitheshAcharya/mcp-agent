"""Tests for Local Agent authentication status states (not_configured, configured, auth_failed, connected)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import settings
from app.services.agent_hub import agent_hub


def test_agents_status_not_configured(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", "")
    agent_hub.clear_auth_failure()

    res = client.get("/api/v1/agents/status")
    assert res.status_code == 200
    data = res.json()
    assert data["auth_configured"] is False
    assert data["auth_status"] == "not_configured"
    assert data["auth_error"] is None


def test_agents_status_configured_but_offline(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", "test-secret-token")
    agent_hub.clear_auth_failure()

    res = client.get("/api/v1/agents/status")
    assert res.status_code == 200
    data = res.json()
    assert data["auth_configured"] is True
    assert data["online_count"] == 0
    assert data["auth_status"] == "configured"
    assert data["auth_error"] is None


def test_agents_status_auth_failed_on_invalid_ws_token(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", "expected-secret-token")
    agent_hub.clear_auth_failure()

    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
        "/api/v1/agents/ws",
        headers={"x-agent-token": "wrong-secret-token"},
    ):
        pass

    res = client.get("/api/v1/agents/status")
    assert res.status_code == 200
    data = res.json()
    assert data["auth_configured"] is True
    assert data["auth_status"] == "auth_failed"
    assert "did not match" in (data["auth_error"] or "")
    # Secret must never be leaked in error response
    assert "expected-secret-token" not in (data["auth_error"] or "")
    assert "wrong-secret-token" not in (data["auth_error"] or "")
    agent_hub.clear_auth_failure()


def test_agents_status_connected_clears_auth_failure(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_agent_token", "expected-secret-token")
    agent_hub.record_auth_failure("Previous mismatch")

    with client.websocket_connect(
        "/api/v1/agents/ws",
        headers={"x-agent-token": "expected-secret-token"},
    ) as ws:
        ws.send_json(
            {
                "type": "register",
                "agent_id": "test-local-agent",
                "agent_name": "Test Agent",
                "agent_version": "0.1.0",
                "os_info": {"system": "Windows"},
                "capabilities": {},
            }
        )
        res = client.get("/api/v1/agents/status")
        assert res.status_code == 200
        data = res.json()
        assert data["auth_configured"] is True
        assert data["online_count"] == 1
        assert data["auth_status"] == "connected"
        assert data["auth_error"] is None
