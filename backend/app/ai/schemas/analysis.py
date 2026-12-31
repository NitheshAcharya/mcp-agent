"""Pydantic v2 schemas for AI requirement analysis and provider status APIs."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

AnalysisProjectType = Literal[
    "web_application",
    "backend_api",
    "full_stack_app",
    "data_pipeline",
    "design_system",
    "automation",
    "cli_tool",
    "mobile_app",
    "general",
]

IntegrationCategory = Literal[
    "development",
    "database",
    "design",
    "productivity",
    "communication",
    "infrastructure",
    "analytics",
    "general",
]

ComplexityLevel = Literal["low", "medium", "high"]
AnalysisStatus = Literal["completed", "partial"]
AnalysisProviderName = Literal["ollama", "openai"]

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def _to_snake_case(value: str) -> str:
    return _NON_ALNUM_RE.sub("_", value.strip().lower()).strip("_")


def _dedupe_trimmed(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in values:
        cleaned = item.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
    return result


class RequirementAnalysis(BaseModel):
    """Strict structured output produced by the requirement analyzer."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    project_summary: str = Field(..., min_length=1, max_length=500)
    project_type: AnalysisProjectType = "general"
    technologies: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)
    integration_categories: list[IntegrationCategory] = Field(default_factory=list)
    complexity: ComplexityLevel = "medium"
    missing_information: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    analysis_status: AnalysisStatus = "completed"

    @field_validator("technologies", "missing_information", "assumptions", mode="after")
    @classmethod
    def _clean_string_lists(cls, values: list[str]) -> list[str]:
        return _dedupe_trimmed(values)

    @field_validator("required_capabilities", mode="after")
    @classmethod
    def _normalize_capabilities(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for item in values:
            snake = _to_snake_case(item)
            if not snake or snake in seen:
                continue
            seen.add(snake)
            normalized.append(snake)
        return normalized

    @field_validator("integration_categories", mode="after")
    @classmethod
    def _dedupe_categories(cls, values: list[IntegrationCategory]) -> list[IntegrationCategory]:
        result: list[IntegrationCategory] = []
        seen: set[str] = set()
        for item in values:
            if item in seen:
                continue
            seen.add(item)
            result.append(item)
        return result


class ProjectAnalyzeRequest(BaseModel):
    """API request payload to analyze a project's natural language requirement."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    prompt: str = Field(..., min_length=1, max_length=4000)
    provider: AnalysisProviderName | None = None
    model: str | None = Field(default=None, max_length=160)

    @field_validator("provider", mode="before")
    @classmethod
    def _normalize_provider(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip().lower()
            if not stripped:
                return None
            if stripped == "groq":
                return "openai"
            return stripped
        return value

    @field_validator("model", mode="before")
    @classmethod
    def _blank_model_to_none(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class ProjectAnalysisRead(BaseModel):
    """Serialized persisted requirement analysis returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    provider: str
    model_name: str
    analysis: RequirementAnalysis
    created_at: datetime
