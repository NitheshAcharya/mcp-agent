"""Version 1 API router aggregation."""

from fastapi import APIRouter

from app.api.v1 import (
    activity,
    agent_tasks,
    agents,
    ai,
    execution_jobs,
    guided_setup,
    health,
    integrations,
    jobs,
    mcp_runtime,
    mcp_servers,
    projects,
    setup_plans,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(projects.router, prefix="/projects", tags=["projects"])
api_router.include_router(integrations.router, prefix="/projects", tags=["integrations"])
api_router.include_router(
    mcp_servers.router,
    prefix="/mcp-servers",
    tags=["mcp-servers"],
    include_in_schema=False,
)
api_router.include_router(mcp_servers.router, prefix="/mcp/servers", tags=["mcp-servers"])
api_router.include_router(mcp_runtime.router, prefix="/mcp/servers", tags=["mcp-runtime"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
api_router.include_router(execution_jobs.router, prefix="/execution-jobs", tags=["execution-jobs"])
api_router.include_router(agents.router, prefix="/agents", tags=["agents"])
api_router.include_router(activity.router, prefix="/activity", tags=["activity"])
api_router.include_router(ai.router, prefix="/ai", tags=["ai"])
api_router.include_router(setup_plans.router, prefix="/setup-plans", tags=["setup-plans"])
api_router.include_router(agent_tasks.router, prefix="/agent-tasks", tags=["agent-tasks"])
api_router.include_router(guided_setup.router, prefix="/guided-setup", tags=["guided-setup"])
