"""Phase 8 REST endpoints for MCP server health checks, credentials, and tool discovery."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.db.session import get_db
from app.schemas.mcp_health import (
    McpCredentialsStatusResponse,
    McpCredentialUpdateRequest,
    McpHealthTriggerRequest,
    McpServerHealthResponse,
    McpToolsDiscoverRequest,
    McpToolsListResponse,
)
from app.services import repositories
from app.services.mcp_runtime_service import McpRuntimeService, get_mcp_runtime_service

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]
RuntimeServiceDep = Annotated[McpRuntimeService, Depends(get_mcp_runtime_service)]


@router.post("/{server_id}/health-check", response_model=McpServerHealthResponse)
async def trigger_server_health_check(
    server_id: uuid.UUID,
    db: DbSession,
    service: RuntimeServiceDep,
    _current_user: CurrentUser,
    payload: Annotated[McpHealthTriggerRequest | None, Body()] = None,
    device_id: str | None = Query(default=None),
) -> McpServerHealthResponse:
    """Trigger a live MCP server health check via the paired Local Agent."""
    return await service.trigger_health_check(
        db,
        server_id,
        payload or McpHealthTriggerRequest(),
        device_id=device_id,
    )


@router.get("/{server_id}/health", response_model=McpServerHealthResponse)
def get_server_health(
    server_id: uuid.UUID,
    db: DbSession,
    service: RuntimeServiceDep,
    _current_user: CurrentUser,
    device_id: str | None = Query(default=None),
    history_limit: int = Query(default=20, ge=1, le=100),
) -> McpServerHealthResponse:
    """Return current MCP server health status and recent probe history."""
    return service.get_health(
        db,
        server_id,
        device_id=device_id,
        history_limit=history_limit,
    )


@router.post("/{server_id}/reconnect", response_model=McpServerHealthResponse)
async def reconnect_server(
    server_id: uuid.UUID,
    db: DbSession,
    service: RuntimeServiceDep,
    _current_user: CurrentUser,
    payload: Annotated[McpHealthTriggerRequest | None, Body()] = None,
    device_id: str | None = Query(default=None),
) -> McpServerHealthResponse:
    """Trigger an MCP server reconnect and health probe via the paired Local Agent."""
    return await service.trigger_reconnect(
        db,
        server_id,
        payload or McpHealthTriggerRequest(),
        device_id=device_id,
    )


@router.get("/{server_id}/credentials", response_model=McpCredentialsStatusResponse)
async def get_server_credentials(
    server_id: uuid.UUID,
    db: DbSession,
    service: RuntimeServiceDep,
    current_user: CurrentUser,
    agent_id: Annotated[str | None, Query()] = None,
    project_id: Annotated[uuid.UUID | None, Query()] = None,
    device_id: Annotated[str | None, Query()] = None,
) -> McpCredentialsStatusResponse:
    """Return non-secret credential requirement presence status for an MCP server."""
    if project_id is not None:
        repositories.assert_project_owner(db, project_id, current_user.id)
    return await service.get_credentials_status(
        db,
        server_id,
        agent_id=agent_id,
        project_id=project_id,
        device_id=device_id,
    )


@router.put("/{server_id}/credentials", response_model=McpCredentialsStatusResponse)
async def update_server_credential(
    server_id: uuid.UUID,
    payload: McpCredentialUpdateRequest,
    db: DbSession,
    service: RuntimeServiceDep,
    current_user: CurrentUser,
    project_id: Annotated[uuid.UUID | None, Query()] = None,
    device_id: Annotated[str | None, Query()] = None,
) -> McpCredentialsStatusResponse:
    """Forward a credential directly to the Local Agent OS keyring (never persisted)."""
    if project_id is not None:
        repositories.assert_project_owner(db, project_id, current_user.id)
    return await service.update_credential(
        db,
        server_id,
        payload,
        project_id=project_id,
        device_id=device_id,
    )


@router.post("/{server_id}/tools/discover", response_model=McpToolsListResponse)
async def discover_server_tools(
    server_id: uuid.UUID,
    db: DbSession,
    service: RuntimeServiceDep,
    _current_user: CurrentUser,
    payload: Annotated[McpToolsDiscoverRequest | None, Body()] = None,
    device_id: str | None = Query(default=None),
) -> McpToolsListResponse:
    """Trigger live MCP tool discovery via the paired Local Agent and persist schemas."""
    return await service.discover_tools(
        db,
        server_id,
        payload or McpToolsDiscoverRequest(),
        device_id=device_id,
    )


@router.get("/{server_id}/tools", response_model=McpToolsListResponse)
def list_server_tools(
    server_id: uuid.UUID,
    db: DbSession,
    service: RuntimeServiceDep,
    _current_user: CurrentUser,
    device_id: str | None = Query(default=None),
) -> McpToolsListResponse:
    """Return persisted discovered MCP tools for a server."""
    return service.list_tools(db, server_id, device_id=device_id)
