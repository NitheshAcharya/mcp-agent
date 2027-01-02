"""Ollama local AI provider adapter."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Literal

import httpx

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
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)


class OllamaProvider(AIProvider):
    """Adapter for a locally running Ollama HTTP server."""

    provider_id: str = "ollama"
    provider_type: Literal["local", "cloud"] = "local"
    display_name: str = "Ollama (Local)"

    def __init__(
        self,
        base_url: str | None = None,
        default_model: str | None = None,
        timeout: float | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        raw_base_url = settings.ollama_base_url if base_url is None else base_url
        raw_default_model = settings.ollama_default_model if default_model is None else default_model
        self.base_url = raw_base_url.strip().rstrip("/")
        self.default_model = raw_default_model.strip()
        self.timeout = settings.ai_request_timeout_seconds if timeout is None else timeout
        self._http_client = http_client

    @contextmanager
    def _client(self, timeout: float) -> Iterator[httpx.Client]:
        if self._http_client is not None:
            yield self._http_client
            return
        with httpx.Client(timeout=timeout) as client:
            yield client

    def _parse_models_payload(self, response: httpx.Response) -> list[ProviderModelInfo]:
        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise MalformedModelResponseError(
                "Ollama returned invalid JSON from /api/tags.",
                details={"provider": self.provider_id},
            ) from exc

        if not isinstance(payload, dict):
            raise MalformedModelResponseError(
                "Ollama /api/tags response must be a JSON object.",
                details={"provider": self.provider_id},
            )

        raw_models = payload.get("models")
        if not isinstance(raw_models, list):
            raise MalformedModelResponseError(
                "Ollama /api/tags response is missing a 'models' list.",
                details={"provider": self.provider_id},
            )

        models: list[ProviderModelInfo] = []
        for entry in raw_models:
            if not isinstance(entry, dict):
                raise MalformedModelResponseError(
                    "Ollama /api/tags contains a malformed model entry.",
                    details={"provider": self.provider_id},
                )
            name = entry.get("name")
            if not isinstance(name, str) or not name.strip():
                raise MalformedModelResponseError(
                    "Ollama /api/tags model entry is missing a valid 'name'.",
                    details={"provider": self.provider_id},
                )
            clean_name = name.strip()
            details = entry.get("details")
            description = ""
            if isinstance(details, dict):
                parts = [
                    str(details.get(key)).strip()
                    for key in ("parameter_size", "quantization_level")
                    if details.get(key)
                ]
                description = ", ".join(parts)
            models.append(
                ProviderModelInfo(
                    id=clean_name,
                    name=clean_name,
                    provider=self.provider_id,
                    installed=True,
                    description=description,
                )
            )
        return models

    def _fetch_models(self, timeout: float) -> list[ProviderModelInfo]:
        url = f"{self.base_url}/api/tags"
        try:
            with self._client(timeout) as client:
                response = client.get(url, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                "Timed out waiting for Ollama to respond.",
                details={"provider": self.provider_id},
            ) from exc
        except httpx.ConnectError as exc:
            raise ProviderUnavailableError(
                f"Ollama is not reachable at {self.base_url}. "
                "Ensure Ollama is installed and running.",
                details={"provider": self.provider_id},
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(
                "Failed to connect to Ollama.",
                details={"provider": self.provider_id},
            ) from exc

        if response.status_code != 200:
            raise ProviderError(
                f"Ollama returned HTTP {response.status_code} while listing models.",
                details={"provider": self.provider_id, "status_code": response.status_code},
            )

        return self._parse_models_payload(response)

    def check_health(self) -> ProviderHealth:
        if (
            settings.app_env.strip().lower() != "development"
            and ("127.0.0.1" in self.base_url or "localhost" in self.base_url)
        ):
            return ProviderHealth(
                provider=self.provider_id,
                display_name=self.display_name,
                provider_type=self.provider_type,
                configured=True,
                available=False,
                status="unavailable",
                default_model=self.default_model,
                message="Local Ollama runtime is only available in local development.",
            )

        probe_timeout = min(self.timeout, 3.0)
        url = f"{self.base_url}/api/tags"
        try:
            with self._client(probe_timeout) as client:
                response = client.get(url, timeout=probe_timeout)
        except (httpx.ConnectError, httpx.TimeoutException):
            return ProviderHealth(
                provider=self.provider_id,
                display_name=self.display_name,
                provider_type=self.provider_type,
                configured=True,
                available=False,
                status="unavailable",
                default_model=self.default_model,
                message=f"Ollama is not reachable at {self.base_url}.",
            )
        except httpx.HTTPError:
            return ProviderHealth(
                provider=self.provider_id,
                display_name=self.display_name,
                provider_type=self.provider_type,
                configured=True,
                available=False,
                status="unavailable",
                default_model=self.default_model,
                message=f"Unable to reach Ollama at {self.base_url}.",
            )

        if response.status_code != 200:
            return ProviderHealth(
                provider=self.provider_id,
                display_name=self.display_name,
                provider_type=self.provider_type,
                configured=True,
                available=False,
                status="error",
                default_model=self.default_model,
                message=f"Ollama returned HTTP {response.status_code}.",
            )

        try:
            models = self._parse_models_payload(response)
        except MalformedModelResponseError as exc:
            return ProviderHealth(
                provider=self.provider_id,
                display_name=self.display_name,
                provider_type=self.provider_type,
                configured=True,
                available=False,
                status="error",
                default_model=self.default_model,
                message=exc.message,
            )

        count = len(models)
        return ProviderHealth(
            provider=self.provider_id,
            display_name=self.display_name,
            provider_type=self.provider_type,
            configured=True,
            available=True,
            status="ready",
            default_model=self.default_model,
            message=f"Ollama is ready ({count} model{'s' if count != 1 else ''} installed).",
            models_count=count,
        )

    def list_models(self) -> list[ProviderModelInfo]:
        return self._fetch_models(timeout=self.timeout)

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        timeout: float | None = None,
        verify_model: bool = True,
    ) -> ProviderGenerationResult:
        selected_model = (model or self.default_model).strip()
        if not selected_model:
            raise ModelNotFoundError(
                "No Ollama model was specified and no default model is configured.",
                details={"provider": self.provider_id},
            )

        req_timeout = self.timeout if timeout is None else timeout

        if verify_model:
            installed_models = self._fetch_models(timeout=req_timeout)
            available_names = [m.name for m in installed_models]
            is_installed = (
                selected_model in available_names
                or (":" not in selected_model and f"{selected_model}:latest" in available_names)
            )
            if not is_installed:
                if available_names:
                    available_text = ", ".join(available_names)
                    message = (
                        f"Ollama model '{selected_model}' is not installed. "
                        f"Available models: {available_text}."
                    )
                else:
                    message = (
                        f"Ollama model '{selected_model}' is not installed "
                        "and no models were found locally."
                    )
                raise ModelNotFoundError(
                    message,
                    details={
                        "provider": self.provider_id,
                        "model": selected_model,
                        "available_models": available_names,
                    },
                )

        url = f"{self.base_url}/api/chat"
        request_body = {
            "model": selected_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.1},
        }

        try:
            with self._client(req_timeout) as client:
                response = client.post(url, json=request_body, timeout=req_timeout)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                f"Ollama request timed out after {req_timeout:g}s.",
                details={"provider": self.provider_id, "model": selected_model},
            ) from exc
        except httpx.ConnectError as exc:
            raise ProviderUnavailableError(
                f"Ollama is not reachable at {self.base_url}. "
                "Ensure Ollama is installed and running.",
                details={"provider": self.provider_id},
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                "Ollama HTTP request failed.",
                details={"provider": self.provider_id, "model": selected_model},
            ) from exc

        if response.status_code == 404:
            raise ModelNotFoundError(
                f"Ollama model '{selected_model}' was not found.",
                details={"provider": self.provider_id, "model": selected_model},
            )
        if response.status_code != 200:
            raise ProviderError(
                f"Ollama returned HTTP {response.status_code} during generation.",
                details={
                    "provider": self.provider_id,
                    "model": selected_model,
                    "status_code": response.status_code,
                },
            )

        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise MalformedModelResponseError(
                "Ollama returned invalid JSON from /api/chat.",
                details={"provider": self.provider_id, "model": selected_model},
            ) from exc

        if not isinstance(payload, dict):
            raise MalformedModelResponseError(
                "Ollama /api/chat response must be a JSON object.",
                details={"provider": self.provider_id, "model": selected_model},
            )

        message_obj = payload.get("message")
        if not isinstance(message_obj, dict):
            raise MalformedModelResponseError(
                "Ollama response is missing a valid 'message' object.",
                details={"provider": self.provider_id, "model": selected_model},
            )

        content = message_obj.get("content")
        if not isinstance(content, str) or not content.strip():
            raise MalformedModelResponseError(
                "Ollama returned an empty or non-text message content.",
                details={"provider": self.provider_id, "model": selected_model},
            )

        raw_model_name = payload.get("model")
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
