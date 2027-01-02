"""Tests for production AI provider defaults, live health probing, and error handling."""

from __future__ import annotations

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from app.ai.providers.gemini_provider import GeminiProvider
from app.ai.providers.registry import resolve_provider_id
from app.core.config import settings
from app.main import app


class _FakeModelsResource:
    def __init__(self, *, exc: Exception | None = None) -> None:
        self._exc = exc

    def list(self) -> list[object]:
        if self._exc is not None:
            raise self._exc
        return []


class _FakeOpenAIClient:
    def __init__(self, *, exc: Exception | None = None) -> None:
        self.models = _FakeModelsResource(exc=exc)


def test_production_default_prefers_gemini_then_groq_then_openai(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "ai_default_provider", "ollama")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "openai_base_url", "")
    assert resolve_provider_id() == "gemini"

    monkeypatch.setattr(settings, "openai_api_key", "sk-test")
    assert resolve_provider_id() == "openai"

    monkeypatch.setattr(settings, "groq_api_key", "gsk-test")
    assert resolve_provider_id() == "groq"

    monkeypatch.setattr(settings, "gemini_api_key", "AIza-test")
    assert resolve_provider_id() == "gemini"


def test_probe_connection_missing_key_returns_not_configured() -> None:
    provider = GeminiProvider(api_key="", default_model="gemini-2.5-flash")
    health = provider.probe_connection()
    assert health.status == "not_configured"
    assert health.available is False
    assert "GEMINI_API_KEY" in health.message


def test_probe_connection_invalid_key_returns_authentication_failed() -> None:
    req = httpx.Request("GET", "https://generativelanguage.googleapis.com/v1beta/openai/models")
    resp = httpx.Response(401, request=req)
    exc = openai.AuthenticationError("Invalid API key", response=resp, body=None)
    provider = GeminiProvider(
        api_key="AIza-invalid",
        default_model="gemini-2.5-flash",
        client=_FakeOpenAIClient(exc=exc),
    )
    health = provider.probe_connection()
    assert health.status == "authentication_failed"
    assert health.available is False
    assert "AIza-invalid" not in health.message


def test_probe_connection_timeout_returns_timeout() -> None:
    req = httpx.Request("GET", "https://generativelanguage.googleapis.com/v1beta/openai/models")
    exc = openai.APITimeoutError(request=req)
    provider = GeminiProvider(
        api_key="AIza-valid",
        default_model="gemini-2.5-flash",
        client=_FakeOpenAIClient(exc=exc),
    )
    health = provider.probe_connection()
    assert health.status == "timeout"
    assert health.available is False


def test_ai_health_probe_endpoint_returns_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", "AIza-valid")
    fake_provider = GeminiProvider(
        api_key="AIza-valid",
        default_model="gemini-2.5-flash",
        client=_FakeOpenAIClient(),
    )
    monkeypatch.setattr(
        "app.ai.providers.registry.get_provider",
        lambda _pid=None: fake_provider,
    )

    with TestClient(app) as client:
        resp = client.get("/api/v1/ai/health?probe=true&provider=gemini")

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    gemini_entry = next(p for p in data["providers"] if p["provider"] == "gemini")
    assert gemini_entry["status"] == "ready"
    assert "AIza-valid" not in resp.text
