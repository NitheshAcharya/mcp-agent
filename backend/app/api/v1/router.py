"""Version 1 API router aggregation."""

from fastapi import APIRouter

from app.api.v1 import activity, ai, health, integrations, jobs, mcp_servers, projects

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(projects.router, prefix="/projects", tags=["projects"])
api_router.include_router(integrations.router, prefix="/projects", tags=["integrations"])
api_router.include_router(mcp_servers.router, prefix="/mcp-servers", tags=["mcp-servers"])
api_router.include_router(mcp_servers.router, prefix="/mcp/servers", tags=["mcp-servers"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
api_router.include_router(activity.router, prefix="/activity", tags=["activity"])
api_router.include_router(ai.router, prefix="/ai", tags=["ai"])
