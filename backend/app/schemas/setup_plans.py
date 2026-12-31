"""Pydantic request and response schemas for Phase 6 MCP setup plans."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.setup_planning.schemas import (
    ApprovalHistoryEntry,
    InstallationMethod,
    SetupComplexity,
    SetupPlanData,
    SetupPlanStatus,
)
from app.schemas.mcp_servers import McpServerRead


class GenerateSetupPlansRequest(BaseModel):
    """Request payload to generate (or regenerate) setup plans for one or more servers."""

    model_config = ConfigDict(extra="forbid")

    server_ids: list[uuid.UUID] = Field(..., min_length=1, max_length=20)
    user_configs: dict[str, dict[str, Any]] = Field(default_factory=dict)

    @field_validator("server_ids")
    @classmethod
    def _dedupe_server_ids(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        seen: set[uuid.UUID] = set()
        deduped: list[uuid.UUID] = []
        for server_id in value:
            if server_id not in seen:
                seen.add(server_id)
                deduped.append(server_id)
        if not deduped:
            raise ValueError("server_ids must contain at least one server ID.")
        return deduped


class UpdateSetupPlanRequest(BaseModel):
    """Request payload to edit non-secret user configuration on an existing setup plan."""

    model_config = ConfigDict(extra="forbid")

    user_config: dict[str, Any]
    notes: str = Field(default="", max_length=1000)


class RegenerateSetupPlanRequest(BaseModel):
    """Request payload to regenerate an existing setup plan from latest metadata."""

    model_config = ConfigDict(extra="forbid")

    user_config: dict[str, Any] | None = None


class PlanDecisionRequest(BaseModel):
    """Request payload to approve or reject a setup plan (no installation executed)."""

    model_config = ConfigDict(extra="forbid")

    notes: str = Field(default="", max_length=1000)


class SetupPlanRead(BaseModel):
    """Serialized Phase 6 setup plan joined with its global MCP server metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    server_id: uuid.UUID
    analysis_id: uuid.UUID | None = None
    status: SetupPlanStatus
    setup_complexity: SetupComplexity
    installation_method: InstallationMethod
    plan_data: SetupPlanData
    user_config: dict[str, Any]
    approval_history: list[ApprovalHistoryEntry]
    approval_notes: str
    approved_at: datetime | None = None
    rejected_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    server: McpServerRead


__all__ = [
    "GenerateSetupPlansRequest",
    "PlanDecisionRequest",
    "RegenerateSetupPlanRequest",
    "SetupPlanRead",
    "UpdateSetupPlanRequest",
]
