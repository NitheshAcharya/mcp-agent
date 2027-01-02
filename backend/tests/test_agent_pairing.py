"""Tests for one-time Local Agent pairing code generation and token exchange."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services.agent_hub import verify_agent_token


def test_agent_pair_code_exchange_and_single_use() -> None:
    with TestClient(app) as client:
        code_resp = client.post("/api/v1/agents/pair-code")
        assert code_resp.status_code == 200
        code_data = code_resp.json()
        code = code_data["code"]
        assert code.startswith("PAIR-")
        assert code_data["expires_in_seconds"] == 300

        exchange_resp = client.post("/api/v1/agents/pair", json={"code": code})
        assert exchange_resp.status_code == 200
        token = exchange_resp.json()["agent_token"]
        assert token.startswith("agt_")
        assert verify_agent_token(token) is True

        # Single-use: second attempt with same code must fail
        reuse_resp = client.post("/api/v1/agents/pair", json={"code": code})
        assert reuse_resp.status_code == 401

        # Invalid code must fail
        bad_resp = client.post("/api/v1/agents/pair", json={"code": "PAIR-000000"})
        assert bad_resp.status_code == 401
