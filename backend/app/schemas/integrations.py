"""Project integration and shared installation summary schemas."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.mcp_servers import McpServerRead

ConfigurationStatus = Literal["pending", "configured", "needs_attention", "disabled"]


class InstallationSummaryRead(BaseModel):
    """Read-only summary of a device-level MCP server installation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    device_id: str
    server_id: uuid.UUID
    installation_status: str
    installed_version: str | None = None
    connection_status: str = "disconnected"
    health_message: str = ""
    last_health_check_at: datetime | None = None
    last_healthy_at: datetime | None = None
    tools_count: int = 0
    tools_last_synced_at: datetime | None = None
    credential_requirements: list[dict[str, Any]] = Field(default_factory=list)
    server: McpServerRead


class ProjectIntegrationUpsert(BaseModel):
    """Payload to attach or update an MCP server integration on a project."""

    enabled: bool = True
    permissions: dict[str, Any] = Field(default_factory=dict)
    configuration_status: ConfigurationStatus = "pending"
    device_id: str | None = None


class ProjectIntegrationUpdate(BaseModel):
    """Payload to partially update a project integration."""

    enabled: bool | None = None
    permissions: dict[str, Any] | None = None
    configuration_status: ConfigurationStatus | None = None


class ProjectIntegrationRead(BaseModel):
    """Serialized project integration with nested installation and server details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    installation_id: uuid.UUID
    enabled: bool
    permissions: dict[str, Any]
    configuration_status: str
    created_at: datetime
    updated_at: datetime
    installation: InstallationSummaryRead
