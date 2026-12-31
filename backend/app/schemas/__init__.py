"""Pydantic request and response schemas."""

from app.schemas.activity_logs import ActivityLogRead
from app.schemas.common import ErrorDetail, ErrorResponse
from app.schemas.discovery import (
    DiscoverProjectRequest,
    DiscoveryResultResponse,
    DiscoverySourceStatus,
    MatchType,
    ProjectRecommendationsResponse,
    RecommendationItemRead,
)
from app.schemas.health import DatabaseHealth, HealthResponse
from app.schemas.integrations import (
    ConfigurationStatus,
    InstallationSummaryRead,
    ProjectIntegrationRead,
    ProjectIntegrationUpdate,
    ProjectIntegrationUpsert,
)
from app.schemas.jobs import ExecutionJobRead
from app.schemas.mcp_servers import McpServerRead
from app.schemas.projects import (
    ProjectCreate,
    ProjectRead,
    ProjectStatus,
    ProjectType,
    ProjectUpdate,
)

__all__ = [
    "ActivityLogRead",
    "ConfigurationStatus",
    "DatabaseHealth",
    "DiscoverProjectRequest",
    "DiscoveryResultResponse",
    "DiscoverySourceStatus",
    "ErrorDetail",
    "ErrorResponse",
    "ExecutionJobRead",
    "HealthResponse",
    "InstallationSummaryRead",
    "MatchType",
    "McpServerRead",
    "ProjectCreate",
    "ProjectIntegrationRead",
    "ProjectIntegrationUpdate",
    "ProjectIntegrationUpsert",
    "ProjectRead",
    "ProjectRecommendationsResponse",
    "ProjectStatus",
    "ProjectType",
    "ProjectUpdate",
    "RecommendationItemRead",
]
