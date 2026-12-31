"""Execution job response schemas (extended for Phase 7 execution tracking)."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ExecutionJobRead(BaseModel):
    """Serialized execution job record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None = None
    setup_plan_id: uuid.UUID | None = None
    server_id: uuid.UUID | None = None
    agent_id: str | None = None
    job_type: str
    status: str
    approval_status: str
    current_step: str = ""
    progress_pct: int = 0
    logs: list[dict[str, Any]] = Field(default_factory=list)
    error_message: str = ""
    result: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
