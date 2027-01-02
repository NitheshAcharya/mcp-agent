"""AI provider discovery, model listing, and health endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.ai.schemas.providers import AiHealthResponse, AiModelsResponse, AiProvidersResponse
from app.ai.services.analysis_service import AnalysisService, get_analysis_service

router = APIRouter()

ServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]


@router.get("/providers", response_model=AiProvidersResponse)
def list_providers(service: ServiceDep) -> AiProvidersResponse:
    return service.list_providers_status()


@router.get("/models", response_model=AiModelsResponse)
def list_models(
    service: ServiceDep,
    provider: str | None = Query(default=None, min_length=1, max_length=64),
) -> AiModelsResponse:
    return service.list_provider_models(provider_id=provider)


@router.get("/health", response_model=AiHealthResponse)
def ai_health(
    service: ServiceDep,
    probe: bool = Query(default=False),
    provider: str | None = Query(default=None, min_length=1, max_length=64),
) -> AiHealthResponse:
    return service.get_ai_health(probe=probe, provider_id=provider)
