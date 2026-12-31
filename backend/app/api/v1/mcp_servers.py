"""MCP server catalog endpoints (read-only)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.db.session import get_db
from app.schemas.mcp_servers import McpServerRead
from app.services import repositories

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[McpServerRead])
def list_mcp_servers(
    db: DbSession,
    _current_user: CurrentUser,
    category: str | None = None,
    verified_status: str | None = None,
    search: str | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[McpServerRead]:
    servers = repositories.list_mcp_servers(
        db,
        category=category,
        verified_status=verified_status,
        search=search,
        limit=limit,
        offset=offset,
    )
    return [McpServerRead.model_validate(server) for server in servers]


@router.get("/{server_id}", response_model=McpServerRead)
def get_mcp_server(
    server_id: uuid.UUID,
    db: DbSession,
    _current_user: CurrentUser,
) -> McpServerRead:
    server = repositories.get_mcp_server(db, server_id)
    return McpServerRead.model_validate(server)
