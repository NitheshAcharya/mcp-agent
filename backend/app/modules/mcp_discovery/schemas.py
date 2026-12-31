"""Schemas for normalized MCP server metadata discovered from external registries."""

from typing import Any, Literal

from pydantic import BaseModel, Field

RuntimeType = Literal["node", "python", "docker", "binary", "remote"]
TransportType = Literal["stdio", "http-sse", "streamable-http"]
CategoryType = Literal["Development", "Database", "Design", "Productivity"]
VerifiedStatus = Literal["verified", "community", "unverified", "deprecated"]


class DiscoveredServer(BaseModel):
    """Normalized, read-only representation of an MCP server registry entry."""

    registry_identifier: str
    name: str
    description: str = ""
    package_name: str
    runtime: RuntimeType
    transport: TransportType
    repository_url: str = ""
    documentation_url: str = ""
    source_url: str = ""
    version: str = ""
    category: CategoryType = "Development"
    capabilities: list[str] = Field(default_factory=list)
    install_metadata: dict[str, Any] = Field(default_factory=dict)
    registry_source: str = "official_mcp_registry"
    verified_status: VerifiedStatus = "unverified"
    is_latest: bool = True
    status: str = "active"
