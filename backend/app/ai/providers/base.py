"""Shared interfaces and data structures for AI providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

ProviderType = Literal["local", "cloud"]
ProviderStatus = Literal[
    "ready",
    "not_configured",
    "unavailable",
    "authentication_failed",
    "timeout",
    "error",
]


@dataclass(frozen=True)
class ProviderModelInfo:
    """Metadata describing a model offered by a provider."""

    id: str
    name: str
    provider: str
    installed: bool = True
    description: str = ""


@dataclass(frozen=True)
class ProviderHealth:
    """Non-destructive health and configuration status for an AI provider."""

    provider: str
    display_name: str
    provider_type: str
    configured: bool
    available: bool
    status: ProviderStatus
    default_model: str
    message: str
    models_count: int | None = None


@dataclass(frozen=True)
class ProviderGenerationResult:
    """Structured result returned from a provider JSON generation call."""

    content: str
    provider: str
    model_name: str


class AIProvider(ABC):
    """Abstract base class implemented by local and cloud AI providers."""

    provider_id: str
    provider_type: ProviderType
    display_name: str
    default_model: str

    @abstractmethod
    def check_health(self) -> ProviderHealth:
        """Check whether the provider is configured and reachable."""

    def probe_connection(self, timeout: float | None = None) -> ProviderHealth:
        """Actively test live connectivity to the provider without mutating state."""
        _ = timeout
        return self.check_health()

    @abstractmethod
    def list_models(self) -> list[ProviderModelInfo]:
        """Return models available or supported for this provider."""

    @abstractmethod
    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        timeout: float | None = None,
    ) -> ProviderGenerationResult:
        """Generate a JSON string response for the given system and user prompts."""
