"""Phase 8 schemas for MCP runtime health checks, credentials, and tool discovery."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ConnectionStatus = Literal["connected", "disconnected", "unhealthy"]
ToolDiscoveryStatus = Literal["discovered", "stale", "unavailable"]


class McpHealthCheckItemRead(BaseModel):
    """Single historical MCP server connectivity probe record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    installation_id: uuid.UUID
    agent_id: str | None = None
    connection_status: ConnectionStatus
    transport: str = ""
    latency_ms: int | None = None
    initialized_ok: bool = False
    error_message: str = ""
    checked_at: datetime


class McpServerHealthResponse(BaseModel):
    """Current MCP server connection health summary and recent probe history."""

    server_id: uuid.UUID
    installation_id: uuid.UUID
    installation_status: str
    connection_status: ConnectionStatus
    health_message: str = ""
    last_health_check_at: datetime | None = None
    last_healthy_at: datetime | None = None
    tools_count: int = 0
    history: list[McpHealthCheckItemRead] = Field(default_factory=list)


class McpHealthTriggerRequest(BaseModel):
    """Request payload to trigger a live health check or reconnect via Local Agent."""

    agent_id: str | None = None
    project_id: uuid.UUID | None = None
    target_client: str = "vscode"


class CredentialRequirementStatus(BaseModel):
    """Non-secret credential requirement presence status (never includes secret values)."""

    name: str
    required: bool = True
    present: bool = False
    backend: str = "keyring"


class McpCredentialsStatusResponse(BaseModel):
    """Credential readiness status for an MCP server on the paired Local Agent."""

    server_id: uuid.UUID
    server_key: str
    agent_connected: bool
    requirements: list[CredentialRequirementStatus] = Field(default_factory=list)
    missing_credentials: list[str] = Field(default_factory=list)
    message: str = ""


class McpCredentialUpdateRequest(BaseModel):
    """Credential update forwarded directly to Local Agent OS keyring (never persisted)."""

    env_var_name: str = Field(..., pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    value: str = Field(..., min_length=1, max_length=4096, repr=False)
    agent_id: str | None = None


class McpToolRead(BaseModel):
    """Discovered MCP tool metadata and JSON input schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    server_id: uuid.UUID
    installation_id: uuid.UUID | None = None
    tool_name: str
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=dict)
    discovery_status: ToolDiscoveryStatus = "discovered"
    discovered_at: datetime
    updated_at: datetime


class McpToolsListResponse(BaseModel):
    """List of discovered MCP tools for a server."""

    server_id: uuid.UUID
    server_name: str
    tools_count: int = 0
    tools_last_synced_at: datetime | None = None
    tools: list[McpToolRead] = Field(default_factory=list)
    message: str = ""


class McpToolsDiscoverRequest(BaseModel):
    """Request payload to trigger live MCP tool discovery via Local Agent."""

    agent_id: str | None = None
    project_id: uuid.UUID | None = None
    target_client: str = "vscode"
    refresh: bool = True
