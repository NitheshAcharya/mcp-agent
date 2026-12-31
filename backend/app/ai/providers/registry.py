"""AI provider factory and registry reading live application settings."""

from collections.abc import Callable

from app.ai.providers.base import AIProvider
from app.ai.providers.gemini_provider import GeminiProvider
from app.ai.providers.groq_provider import GroqProvider
from app.ai.providers.ollama import OllamaProvider
from app.ai.providers.openai_provider import OpenAIProvider
from app.core.config import settings
from app.core.errors import ProviderNotFoundError

_PROVIDER_BUILDERS: dict[str, Callable[[], AIProvider]] = {
    GroqProvider.provider_id: GroqProvider,
    GeminiProvider.provider_id: GeminiProvider,
    OllamaProvider.provider_id: OllamaProvider,
    OpenAIProvider.provider_id: OpenAIProvider,
}

_PROVIDER_ALIASES: dict[str, str] = {}


def resolve_provider_id(provider_id: str | None = None) -> str:
    """Resolve a provider ID (applying OpenAI-compatible aliases) without instantiating."""
    raw = settings.ai_default_provider if provider_id is None else provider_id
    normalized = raw.strip().lower()
    return _PROVIDER_ALIASES.get(normalized, normalized)


def build_provider(provider_id: str) -> AIProvider:
    """Instantiate a provider by ID using current settings."""
    normalized = resolve_provider_id(provider_id)
    builder = _PROVIDER_BUILDERS.get(normalized)
    if builder is None:
        supported = ", ".join(_PROVIDER_BUILDERS.keys())
        raise ProviderNotFoundError(
            f"Unknown AI provider '{provider_id}'. Supported providers: {supported}.",
            details={
                "provider": provider_id,
                "supported_providers": list(_PROVIDER_BUILDERS.keys()),
            },
        )
    return builder()


def get_provider(provider_id: str | None = None) -> AIProvider:
    """Resolve the requested AI provider or the configured default provider."""
    target = settings.ai_default_provider if provider_id is None else provider_id
    return build_provider(target)


def list_providers() -> list[AIProvider]:
    """Return fresh instances of all registered AI providers."""
    return [builder() for builder in _PROVIDER_BUILDERS.values()]
