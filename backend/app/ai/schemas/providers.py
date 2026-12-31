"""Pydantic v2 schemas for AI provider discovery, model listing, and health endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ProviderModelRead(BaseModel):
    """Descriptor for an AI model exposed by a provider."""

    id: str
    name: str
    provider: str
    installed: bool = True
    description: str = ""


class ProviderInfoRead(BaseModel):
    """Availability and configuration summary for a single AI provider."""

    provider: str
    display_name: str
    provider_type: str
    configured: bool
    available: bool
    status: str
    default_model: str | None = None
    message: str = ""
    models_count: int | None = None


class AiProvidersResponse(BaseModel):
    """Response listing all configured/known AI providers and the default selection."""

    default_provider: str
    providers: list[ProviderInfoRead] = Field(default_factory=list)


class AiModelsResponse(BaseModel):
    """Response listing available models for a specific AI provider."""

    provider: str
    models: list[ProviderModelRead] = Field(default_factory=list)


class AiHealthResponse(BaseModel):
    """Aggregated health report for the AI provider layer."""

    status: Literal["ok", "degraded"]
    default_provider: str
    providers: list[ProviderInfoRead] = Field(default_factory=list)
