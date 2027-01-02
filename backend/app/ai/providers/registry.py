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
    GeminiProvider.provider_id: GeminiProvider,
    GroqProvider.provider_id: GroqProvider,
    OpenAIProvider.provider_id: OpenAIProvider,
    OllamaProvider.provider_id: OllamaProvider,
}

_CLOUD_PREFERRED_ORDER: tuple[str, ...] = (
    GeminiProvider.provider_id,
    GroqProvider.provider_id,
    OpenAIProvider.provider_id,
)

_PROVIDER_ALIASES: dict[str, str] = {}


def _resolve_cloud_default() -> str:
    if settings.gemini_api_key.strip():
        return GeminiProvider.provider_id
    if settings.effective_groq_api_key.strip():
        return GroqProvider.provider_id
    if settings.openai_api_key.strip():
        return OpenAIProvider.provider_id
    return _CLOUD_PREFERRED_ORDER[0]


def resolve_provider_id(provider_id: str | None = None) -> str:
    """Resolve a provider ID without instantiating the provider."""
    raw = settings.ai_default_provider if provider_id is None else provider_id
    normalized = raw.strip().lower()
    if (
        provider_id is None
        and normalized == OllamaProvider.provider_id
        and settings.app_env.strip().lower() != "development"
    ):
        return _resolve_cloud_default()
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
    target = resolve_provider_id(provider_id)
    return build_provider(target)


def list_providers() -> list[AIProvider]:
    """Return fresh instances of all registered AI providers."""
    return [builder() for builder in _PROVIDER_BUILDERS.values()]
