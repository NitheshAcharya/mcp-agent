"""Pydantic request and response schemas for MCP discovery and recommendations."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.mcp_servers import McpServerRead

DiscoverySourceStatus = Literal["live_registry", "registry_partial", "catalog_fallback"]
MatchType = Literal["full", "partial"]


class DiscoverProjectRequest(BaseModel):
    """Options controlling MCP server discovery and recommendation ranking."""

    include_catalog: bool = True
    max_results: int = Field(default=10, ge=1, le=25)
    use_registry: bool = True


class RecommendationItemRead(BaseModel):
    """Serialized ranked recommendation joined with its global MCP server record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    analysis_id: uuid.UUID | None = None
    server_id: uuid.UUID
    rank: int
    score: float
    match_type: MatchType
    matched_capabilities: list[str]
    missing_capabilities: list[str]
    score_breakdown: dict[str, Any]
    explanation: str
    created_at: datetime
    server: McpServerRead


class DiscoveryResultResponse(BaseModel):
    """Result returned after executing discovery, persistence, and ranking."""

    project_id: uuid.UUID
    analysis_id: uuid.UUID
    analysis_summary: str
    source_status: DiscoverySourceStatus
    registry_queries: list[str]
    discovered_count: int
    persisted_servers_count: int
    evaluated_candidates_count: int
    excluded_count: int
    uncovered_capabilities: list[str]
    warnings: list[str]
    generated_at: datetime
    recommendations: list[RecommendationItemRead]


class ProjectRecommendationsResponse(BaseModel):
    """Persisted recommendation snapshot for a project workspace."""

    project_id: uuid.UUID
    analysis_id: uuid.UUID | None = None
    analysis_summary: str | None = None
    required_capabilities: list[str]
    uncovered_capabilities: list[str]
    generated_at: datetime | None = None
    recommendations: list[RecommendationItemRead]
