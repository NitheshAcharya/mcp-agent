"""MCP server registry discovery, caching, and metadata normalization."""

from app.modules.mcp_discovery.cache import DiscoveryCache
from app.modules.mcp_discovery.normalizer import (
    deduplicate_servers,
    normalize_registry_entry,
    validate_external_url,
)
from app.modules.mcp_discovery.registry_client import MCPRegistryClient, build_search_queries
from app.modules.mcp_discovery.schemas import DiscoveredServer

__all__ = [
    "DiscoveredServer",
    "DiscoveryCache",
    "MCPRegistryClient",
    "build_search_queries",
    "deduplicate_servers",
    "normalize_registry_entry",
    "validate_external_url",
]
