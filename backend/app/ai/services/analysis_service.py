"""Service layer coordinating AI providers, requirement analysis, and persistence."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.ai.analyzer.requirement_analyzer import RequirementAnalyzer
from app.ai.analyzer.validator import AnalysisValidationError
from app.ai.providers import registry
from app.ai.providers.base import AIProvider, ProviderHealth, ProviderModelInfo
from app.ai.schemas.analysis import ProjectAnalyzeRequest
from app.ai.schemas.providers import (
    AiHealthResponse,
    AiModelsResponse,
    AiProvidersResponse,
    ProviderInfoRead,
    ProviderModelRead,
)
from app.core.errors import BadRequestError, MalformedModelResponseError
from app.models.entities import ProjectAnalysis
from app.services import repositories


def _to_provider_info(health: ProviderHealth) -> ProviderInfoRead:
    return ProviderInfoRead(
        provider=health.provider,
        display_name=health.display_name,
        provider_type=health.provider_type,
        configured=health.configured,
        available=health.available,
        status=health.status,
        default_model=health.default_model,
        message=health.message,
        models_count=health.models_count,
    )


def _to_provider_model(model: ProviderModelInfo) -> ProviderModelRead:
    return ProviderModelRead(
        id=model.id,
        name=model.name,
        provider=model.provider,
        installed=model.installed,
        description=model.description,
    )


class AnalysisService:
    """Coordinates provider status checks, structured requirement analysis, and persistence."""

    def __init__(
        self,
        *,
        analyzer: RequirementAnalyzer | None = None,
        provider: AIProvider | None = None,
        providers_factory: Callable[[], list[AIProvider]] | None = None,
        provider_resolver: Callable[[str | None], AIProvider] | None = None,
    ) -> None:
        self._analyzer = analyzer if analyzer is not None else RequirementAnalyzer()
        self._provider = provider
        self._providers_factory = providers_factory
        self._provider_resolver = provider_resolver

    def _get_all_providers(self) -> list[AIProvider]:
        if self._providers_factory is not None:
            return self._providers_factory()
        return registry.list_providers()

    def _resolve_provider(self, provider_id: str | None) -> AIProvider:
        if self._provider is not None and provider_id is None:
            return self._provider
        if self._provider_resolver is not None:
            return self._provider_resolver(provider_id)
        return registry.get_provider(provider_id)

    def list_providers_status(self) -> AiProvidersResponse:
        """Return availability and configuration metadata for all registered AI providers."""
        statuses = [_to_provider_info(prov.check_health()) for prov in self._get_all_providers()]
        return AiProvidersResponse(
            default_provider=registry.resolve_provider_id(),
            providers=statuses,
        )

    def get_ai_health(
        self,
        *,
        probe: bool = False,
        provider_id: str | None = None,
    ) -> AiHealthResponse:
        """Return aggregated health status across all registered AI providers."""
        listing = self.list_providers_status()
        target_provider_id = registry.resolve_provider_id(provider_id)
        providers = list(listing.providers)

        if probe:
            target_provider = self._resolve_provider(provider_id)
            probed = _to_provider_info(target_provider.probe_connection())
            replaced = False
            for idx, item in enumerate(providers):
                if item.provider == probed.provider:
                    providers[idx] = probed
                    replaced = True
                    break
            if not replaced:
                providers.insert(0, probed)
            target_ready = probed.status == "ready"
            return AiHealthResponse(
                status="ok" if target_ready else "degraded",
                default_provider=target_provider_id,
                providers=providers,
            )

        any_ready = any(item.status == "ready" for item in providers)
        return AiHealthResponse(
            status="ok" if any_ready else "degraded",
            default_provider=listing.default_provider,
            providers=providers,
        )

    def list_provider_models(self, provider_id: str | None = None) -> AiModelsResponse:
        """Return available or preset models for the selected (or default) AI provider."""
        selected = self._resolve_provider(provider_id)
        models = [_to_provider_model(item) for item in selected.list_models()]
        return AiModelsResponse(
            provider=selected.provider_id,
            models=models,
        )

    def analyze_and_persist(
        self,
        db: Session,
        project_id: uuid.UUID | str,
        request: ProjectAnalyzeRequest,
        provider: AIProvider | None = None,
    ) -> ProjectAnalysis:
        """Verify project existence, analyze the requirement, and persist the result."""
        # Verify the project exists before invoking any LLM provider.
        project = repositories.get_project(db, project_id)

        selected_provider = (
            provider
            if provider is not None
            else (
                self._provider
                if self._provider is not None and request.provider is None
                else self._resolve_provider(request.provider)
            )
        )

        try:
            analysis, provider_name, model_name = self._analyzer.analyze(
                prompt=request.prompt,
                provider=selected_provider,
                model=request.model,
            )
        except AnalysisValidationError as exc:
            raise MalformedModelResponseError(
                exc.message,
                details={"provider": selected_provider.provider_id},
            ) from None
        except ValueError as exc:
            raise BadRequestError(str(exc)) from None

        return repositories.create_project_analysis(
            db,
            project_id=project.id,
            analysis_dict=analysis.model_dump(),
            provider=provider_name,
            model_name=model_name,
        )


def get_analysis_service() -> AnalysisService:
    """FastAPI dependency returning a default AnalysisService instance."""
    return AnalysisService()
