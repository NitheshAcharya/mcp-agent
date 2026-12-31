"""MCP server catalog response schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class McpServerRead(BaseModel):
    """Serialized global MCP server catalog record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str
    package_name: str
    runtime: str
    transport: str
    source_url: str
    category: str
    capabilities: list[Any]
    verified_status: str
    registry_identifier: str | None = None
    title: str = ""
    version: str = ""
    repository_url: str = ""
    documentation_url: str = ""
    install_metadata: dict[str, Any] = Field(default_factory=dict)
    registry_source: str = "catalog_seed"
    last_discovered_at: datetime | None = None
    created_at: datetime
