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
from app.schemas.execution import (
    AgentsStatusResponse,
    CreateExecutionJobRequest,
    ExecutionJobStatus,
    LocalAgentRead,
    LocalAgentStatus,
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
from app.schemas.setup_plans import (
    GenerateSetupPlansRequest,
    PlanDecisionRequest,
    RegenerateSetupPlanRequest,
    SetupPlanRead,
    UpdateSetupPlanRequest,
)

__all__ = [
    "ActivityLogRead",
    "AgentsStatusResponse",
    "ConfigurationStatus",
    "CreateExecutionJobRequest",
    "DatabaseHealth",
    "DiscoverProjectRequest",
    "DiscoveryResultResponse",
    "DiscoverySourceStatus",
    "ErrorDetail",
    "ErrorResponse",
    "ExecutionJobRead",
    "ExecutionJobStatus",
    "GenerateSetupPlansRequest",
    "HealthResponse",
    "InstallationSummaryRead",
    "LocalAgentRead",
    "LocalAgentStatus",
    "MatchType",
    "McpServerRead",
    "PlanDecisionRequest",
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
    "RegenerateSetupPlanRequest",
    "SetupPlanRead",
    "UpdateSetupPlanRequest",
]
