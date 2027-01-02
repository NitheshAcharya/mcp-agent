"""OpenAI cloud AI provider adapter."""

from typing import Any, Literal

import openai

from app.ai.providers.base import (
    AIProvider,
    ProviderGenerationResult,
    ProviderHealth,
    ProviderModelInfo,
)
from app.core.config import settings
from app.core.errors import (
    MalformedModelResponseError,
    ModelNotFoundError,
    ProviderAuthError,
    ProviderError,
    ProviderNotConfiguredError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

OPENAI_PRESET_MODELS: tuple[tuple[str, str], ...] = (
    ("gpt-4o-mini", "Fast, cost-effective general and structured JSON model."),
    ("gpt-4o", "High-capability multimodal model for complex analysis."),
    ("gpt-4.1-mini", "Fast GPT-4.1 family model optimized for coding and JSON."),
    ("gpt-4.1", "Flagship GPT-4.1 model for deep reasoning and analysis."),
)


class OpenAIProvider(AIProvider):
    """Adapter for OpenAI's Chat Completions API using the official SDK."""

    provider_id: str = "openai"
    provider_type: Literal["local", "cloud"] = "cloud"
    display_name: str = "OpenAI"
    api_key_env_var: str = "OPENAI_API_KEY"

    def __init__(
        self,
        api_key: str | None = None,
        default_model: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
        client: Any | None = None,
    ) -> None:
        raw_api_key = settings.openai_api_key if api_key is None else api_key
        raw_default_model = settings.openai_default_model if default_model is None else default_model
        raw_base_url = settings.openai_base_url if base_url is None else base_url
        self.api_key = raw_api_key.strip()
        self.default_model = raw_default_model.strip()
        self.base_url = raw_base_url.strip().rstrip("/").removesuffix("/chat/completions")
        self.timeout = settings.ai_request_timeout_seconds if timeout is None else timeout
        self._client = client

    def _get_client(self, timeout: float) -> Any:
        if self._client is not None:
            return self._client
        client_kwargs: dict[str, Any] = {
            "api_key": self.api_key,
            "timeout": timeout,
            "max_retries": 0,
        }
        if self.base_url:
            client_kwargs["base_url"] = self.base_url
        return openai.OpenAI(**client_kwargs)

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
                message=(
                    f"{self.display_name} API key is not configured. "
                    f"Set {self.api_key_env_var} in the backend environment."
                ),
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
            message=(
                f"{self.display_name} API key configured "
                "(live connectivity verified on analysis request)."
            ),
            models_count=len(models),
        )

    def probe_connection(self, timeout: float | None = None) -> ProviderHealth:
        """Perform a lightweight live connectivity check without exposing secrets."""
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
                message=(
                    f"{self.display_name} is not configured. "
                    f"Add {self.api_key_env_var} to the backend environment."
                ),
                models_count=len(models),
            )

        probe_timeout = min(self.timeout if timeout is None else timeout, 8.0)
        try:
            import openai
        except ImportError:
            return ProviderHealth(
                provider=self.provider_id,
                display_name=self.display_name,
                provider_type=self.provider_type,
                configured=True,
                available=False,
                status="unavailable",
                default_model=self.default_model,
                message="The 'openai' Python package is not installed on the backend.",
                models_count=len(models),
            )

        try:
            client = self._get_client(timeout=probe_timeout)
            client.models.list()
            return ProviderHealth(
                provider=self.provider_id,
                display_name=self.display_name,
                provider_type=self.provider_type,
                configured=True,
                available=True,
                status="ready",
                default_model=self.default_model,
                message=f"{self.display_name} is connected and ready ({self.default_model}).",
                models_count=len(models),
            )
        except openai.AuthenticationError:
            return ProviderHealth(
                provider=self.provider_id,
                display_name=self.display_name,
                provider_type=self.provider_type,
                configured=True,
                available=False,
                status="authentication_failed",
                default_model=self.default_model,
                message=(
                    f"{self.display_name} authentication failed. "
                    f"Verify {self.api_key_env_var} in the backend environment."
                ),
                models_count=len(models),
            )
        except (openai.APITimeoutError, TimeoutError):
            return ProviderHealth(
                provider=self.provider_id,
                display_name=self.display_name,
                provider_type=self.provider_type,
                configured=True,
                available=False,
                status="timeout",
                default_model=self.default_model,
                message=f"{self.display_name} connection test timed out after {probe_timeout:g}s.",
                models_count=len(models),
            )
        except (openai.APIError, OSError):
            return ProviderHealth(
                provider=self.provider_id,
                display_name=self.display_name,
                provider_type=self.provider_type,
                configured=True,
                available=False,
                status="unavailable",
                default_model=self.default_model,
                message=f"{self.display_name} is currently unavailable.",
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
            for model_id, description in OPENAI_PRESET_MODELS
        ]
        preset_ids = {model_id for model_id, _ in OPENAI_PRESET_MODELS}
        if self.default_model and self.default_model not in preset_ids:
            models.append(
                ProviderModelInfo(
                    id=self.default_model,
                    name=self.default_model,
                    provider=self.provider_id,
                    installed=configured,
                    description=f"Configured custom default {self.display_name} model.",
                )
            )
        return models

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        timeout: float | None = None,
    ) -> ProviderGenerationResult:
        if not self.api_key:
            raise ProviderNotConfiguredError(
                f"{self.display_name} API key is not configured. "
                f"Set {self.api_key_env_var} in the backend environment.",
                details={"provider": self.provider_id},
            )

        selected_model = (model or self.default_model).strip()
        if not selected_model:
            raise ModelNotFoundError(
                f"No {self.display_name} model was specified and no default model is configured.",
                details={"provider": self.provider_id},
            )

        req_timeout = self.timeout if timeout is None else timeout
        client = self._get_client(timeout=req_timeout)

        try:
            response = client.chat.completions.create(
                model=selected_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
                timeout=req_timeout,
            )
        except openai.AuthenticationError as exc:
            raise ProviderAuthError(
                f"{self.display_name} rejected the configured API key. "
                f"Verify {self.api_key_env_var} and try again.",
                details={"provider": self.provider_id},
            ) from exc
        except openai.APITimeoutError as exc:
            raise ProviderTimeoutError(
                f"{self.display_name} request timed out after {req_timeout:g}s.",
                details={"provider": self.provider_id, "model": selected_model},
            ) from exc
        except openai.APIConnectionError as exc:
            raise ProviderUnavailableError(
                f"Could not connect to the {self.display_name} API.",
                details={"provider": self.provider_id},
            ) from exc
        except openai.NotFoundError as exc:
            raise ModelNotFoundError(
                f"{self.display_name} model '{selected_model}' was not found or is not accessible.",
                details={"provider": self.provider_id, "model": selected_model},
            ) from exc
        except openai.APIStatusError as exc:
            status_code = getattr(exc, "status_code", None)
            detail: dict[str, Any] = {"provider": self.provider_id, "model": selected_model}
            if status_code is not None:
                detail["status_code"] = status_code
            status_text = f"HTTP {status_code}" if status_code is not None else "an error status"
            raise ProviderError(
                f"{self.display_name} returned {status_text} during generation.",
                details=detail,
            ) from exc

        choices = getattr(response, "choices", None)
        if not choices or not isinstance(choices, (list, tuple)):
            raise MalformedModelResponseError(
                f"{self.display_name} response is missing completion choices.",
                details={"provider": self.provider_id, "model": selected_model},
            )

        message_obj = getattr(choices[0], "message", None)
        content = getattr(message_obj, "content", None)
        if not isinstance(content, str) or not content.strip():
            raise MalformedModelResponseError(
                f"{self.display_name} returned an empty or non-text completion message.",
                details={"provider": self.provider_id, "model": selected_model},
            )

        raw_model_name = getattr(response, "model", None)
        model_name = (
            raw_model_name.strip()
            if isinstance(raw_model_name, str) and raw_model_name.strip()
            else selected_model
        )
        return ProviderGenerationResult(
            content=content,
            provider=self.provider_id,
            model_name=model_name,
        )
