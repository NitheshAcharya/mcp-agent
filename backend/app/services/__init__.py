"""Cross-module orchestration and persistence repository services."""

from app.services import execution_service, repositories
from app.services.agent_hub import AgentHub, agent_hub, get_agent_hub, verify_agent_token
from app.services.discovery_service import DiscoveryService, get_discovery_service
from app.services.mcp_runtime_service import (
    McpRuntimeService,
    get_mcp_runtime_service,
    mcp_runtime_service,
)
from app.services.orchestration_service import (
    OrchestrationService,
    get_orchestration_service,
    orchestration_service,
)
from app.services.repositories import (
    create_project_analysis,
    get_setup_plan,
    list_project_analyses,
    list_project_recommendations,
    list_setup_plans_for_project,
    record_setup_plan_decision,
    replace_project_recommendations,
    save_setup_plan_edit,
    upsert_discovered_mcp_server,
    upsert_setup_plan,
)
from app.services.setup_plan_service import SetupPlanService, get_setup_plan_service

__all__ = [
    "AgentHub",
    "DiscoveryService",
    "McpRuntimeService",
    "OrchestrationService",
    "SetupPlanService",
    "agent_hub",
    "create_project_analysis",
    "execution_service",
    "get_agent_hub",
    "get_discovery_service",
    "get_mcp_runtime_service",
    "get_orchestration_service",
    "get_setup_plan",
    "get_setup_plan_service",
    "list_project_analyses",
    "list_project_recommendations",
    "list_setup_plans_for_project",
    "mcp_runtime_service",
    "orchestration_service",
    "record_setup_plan_decision",
    "replace_project_recommendations",
    "repositories",
    "save_setup_plan_edit",
    "upsert_discovered_mcp_server",
    "upsert_setup_plan",
    "verify_agent_token",
]
