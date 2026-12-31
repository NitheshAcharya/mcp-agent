"""Tests for native Groq and Google Gemini AI provider adapters."""

from __future__ import annotations

from app.ai.providers.gemini_provider import GeminiProvider
from app.ai.providers.groq_provider import GroqProvider
from app.ai.providers.registry import build_provider, list_providers
from app.core.config import Settings


def test_registry_includes_groq_and_gemini() -> None:
    provider_ids = {p.provider_id for p in list_providers()}
    assert {"groq", "gemini", "ollama", "openai"}.issubset(provider_ids)
    assert isinstance(build_provider("groq"), GroqProvider)
    assert isinstance(build_provider("gemini"), GeminiProvider)


def test_effective_groq_api_key_reuses_openai_groq_config() -> None:
    cfg = Settings(
        _env_file=None,
        ai_default_provider="groq",
        groq_api_key="",
        openai_api_key="gsk_existing_key_123",
        openai_base_url="https://api.groq.com/openai/v1",
    )
    assert cfg.effective_groq_api_key == "gsk_existing_key_123"
    assert cfg.is_groq_configured is True


def test_groq_and_gemini_health_messages() -> None:
    groq_unset = GroqProvider(api_key="")
    assert groq_unset.check_health().status == "not_configured"
    assert "GROQ_API_KEY" in groq_unset.check_health().message

    gemini_unset = GeminiProvider(api_key="")
    assert gemini_unset.check_health().status == "not_configured"
    assert "GEMINI_API_KEY" in gemini_unset.check_health().message

    gemini_ready = GeminiProvider(api_key="AIza-test-key")
    assert gemini_ready.check_health().status == "ready"
    assert gemini_ready.display_name == "Google Gemini"
