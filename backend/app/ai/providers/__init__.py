"""AI provider abstractions, adapters, and registry."""

from app.ai.providers.base import (
    AIProvider,
    ProviderGenerationResult,
    ProviderHealth,
    ProviderModelInfo,
)
from app.ai.providers.gemini_provider import GeminiProvider
from app.ai.providers.groq_provider import GroqProvider
from app.ai.providers.ollama import OllamaProvider
from app.ai.providers.openai_provider import OpenAIProvider
from app.ai.providers.registry import build_provider, get_provider, list_providers

__all__ = [
    "AIProvider",
    "GeminiProvider",
    "GroqProvider",
    "OllamaProvider",
    "OpenAIProvider",
    "ProviderGenerationResult",
    "ProviderHealth",
    "ProviderModelInfo",
    "build_provider",
    "get_provider",
    "list_providers",
]
