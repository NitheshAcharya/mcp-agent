"""Pydantic request and response schemas for Phase 7 local agents and execution jobs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ExecutionJobStatus = Literal[
    "pending",
    "queued",
    "agent_connected",
    "validating",
    "installing",
    "configuring",
    "verifying",
    "completed",
    "failed",
    "cancelled",
    "requires_user_action",
    "running",
    "succeeded",
]

LocalAgentStatus = Literal["online", "offline", "busy"]
AgentAuthStatus = Literal["not_configured", "configured", "auth_failed", "connected"]


class CreateExecutionJobRequest(BaseModel):
    """Request body to queue and optionally dispatch an approved setup plan."""

    setup_plan_id: uuid.UUID
    agent_id: str | None = Field(default=None, max_length=200)
    target_client: str = Field(default="claude_desktop", min_length=1, max_length=64)
    overwrite_approved: bool = False


class LocalAgentRead(BaseModel):
    """Serialized paired local companion agent status record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str = ""
    status: LocalAgentStatus = "offline"
    agent_version: str = ""
    os_info: str = ""
    capabilities: dict[str, Any] = Field(default_factory=dict)
    last_heartbeat_at: datetime | None = None
    connected_at: datetime | None = None
    connected: bool = False
    created_at: datetime
    updated_at: datetime


class AgentsStatusResponse(BaseModel):
    """Combined persisted and live WebSocket status for local companion agents."""

    online_count: int = 0
    auth_configured: bool = False
    auth_status: AgentAuthStatus = "not_configured"
    auth_error: str | None = None
    agents: list[LocalAgentRead] = Field(default_factory=list)
