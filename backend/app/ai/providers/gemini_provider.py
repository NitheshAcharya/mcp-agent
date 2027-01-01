"""Google Gemini cloud AI provider adapter (OpenAI-compatible endpoint)."""

from typing import Any, Literal

from app.ai.providers.base import ProviderHealth, ProviderModelInfo
from app.ai.providers.openai_provider import OpenAIProvider
from app.core.config import settings
from app.core.errors import ProviderNotConfiguredError

GEMINI_PRESET_MODELS: tuple[tuple[str, str], ...] = (
    ("gemini-2.5-flash", "Fast, capable Gemini 2.5 Flash model for structured JSON."),
    ("gemini-2.5-pro", "High-reasoning Gemini 2.5 Pro model for complex analysis."),
    ("gemini-2.0-flash", "Lightweight Gemini 2.0 Flash model for low-latency tasks."),
)


class GeminiProvider(OpenAIProvider):
    """Native Google Gemini adapter using Gemini's OpenAI-compatible Chat Completions API."""

    provider_id: str = "gemini"
    provider_type: Literal["local", "cloud"] = "cloud"
    display_name: str = "Google Gemini"
    api_key_env_var: str = "GEMINI_API_KEY"

    def __init__(
        self,
        api_key: str | None = None,
        default_model: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
        client: Any | None = None,
    ) -> None:
        raw_api_key = settings.gemini_api_key if api_key is None else api_key
        raw_default_model = settings.gemini_default_model if default_model is None else default_model
        raw_base_url = settings.gemini_base_url if base_url is None else base_url
        super().__init__(
            api_key=raw_api_key,
            default_model=raw_default_model,
            base_url=raw_base_url,
            timeout=timeout,
            client=client,
        )

    def check_health(self) -> ProviderHealth:
        models = self.list_models()
        if not self.api_key:
            return ProviderHealth(
                provider=self.provider_id,
                display_name=self.display_name,
                provider_type=self.provider_type,
                configured=False,
                available=False,
                status="not_configured",
                default_model=self.default_model,
                message="Gemini API key is not configured. Set GEMINI_API_KEY in the backend environment.",
                models_count=len(models),
            )
        return ProviderHealth(
            provider=self.provider_id,
            display_name=self.display_name,
            provider_type=self.provider_type,
            configured=True,
            available=True,
            status="ready",
            default_model=self.default_model,
            message="Google Gemini API key configured (live connectivity verified on analysis request).",
            models_count=len(models),
        )

    def list_models(self) -> list[ProviderModelInfo]:
        configured = bool(self.api_key)
        models: list[ProviderModelInfo] = [
            ProviderModelInfo(
                id=model_id,
                name=model_id,
                provider=self.provider_id,
                installed=configured,
                description=description,
            )
            for model_id, description in GEMINI_PRESET_MODELS
        ]
        preset_ids = {model_id for model_id, _ in GEMINI_PRESET_MODELS}
        if self.default_model and self.default_model not in preset_ids:
            models.append(
                ProviderModelInfo(
                    id=self.default_model,
                    name=self.default_model,
                    provider=self.provider_id,
                    installed=configured,
                    description="Configured custom default Gemini model.",
                )
            )
        return models

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        timeout: float | None = None,
    ) -> Any:
        if not self.api_key:
            raise ProviderNotConfiguredError(
                "Gemini API key is not configured. Set GEMINI_API_KEY in the backend environment.",
                details={"provider": self.provider_id},
            )
        return super().generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            model=model,
            timeout=timeout,
        )
