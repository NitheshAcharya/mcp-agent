"""Project request and response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ProjectType = Literal[
    "general",
    "web_app",
    "backend_api",
    "data_pipeline",
    "design_system",
    "automation",
    "cli_tool",
]
ProjectStatus = Literal["draft", "active", "archived"]


class ProjectCreate(BaseModel):
    """Payload to create a new project workspace."""

    name: str = Field(..., min_length=1, max_length=160)
    description: str = ""
    project_type: ProjectType = "general"
    status: ProjectStatus = "active"
    natural_language_prompt: str = ""
    development_goal: str = ""

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class ProjectUpdate(BaseModel):
    """Payload to partially update an existing project workspace."""

    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    project_type: ProjectType | None = None
    status: ProjectStatus | None = None
    natural_language_prompt: str | None = None
    development_goal: str | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @model_validator(mode="after")
    def _reject_explicit_null_name(self) -> ProjectUpdate:
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Project name cannot be null.")
        return self


class ProjectRead(BaseModel):
    """Serialized project workspace returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str
    project_type: ProjectType
    status: ProjectStatus
    natural_language_prompt: str
    development_goal: str
    created_at: datetime
    updated_at: datetime
