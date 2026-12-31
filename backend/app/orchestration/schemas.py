"""Pydantic v2 schemas for Phase 9 AI task orchestration."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

OperationCategory = Literal["read_only", "data_modification", "destructive", "uncertain"]
TaskRunStatus = Literal[
    "pending",
    "planning",
    "awaiting_approval",
    "running",
    "completed",
    "failed",
    "cancelled",
]
TaskStepStatus = Literal[
    "pending",
    "awaiting_approval",
    "running",
    "completed",
    "failed",
    "cancelled",
    "skipped",
]
ApprovalStatus = Literal["not_required", "pending", "approved", "rejected"]
StepType = Literal["tool_call", "summarize", "noop"]


class DiscoveredToolContext(BaseModel):
    """Normalized MCP tool metadata passed to the AI task planner."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    server_id: str = Field(..., min_length=1)
    server_name: str = Field(..., min_length=1)
    connection_status: str = Field(..., min_length=1)
    enabled: bool
    tool_name: str = Field(..., min_length=1)
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=dict)
    permissions: dict[str, Any] = Field(default_factory=dict)


class OrchestrationStepPlan(BaseModel):
    """Single planned step in a multi-step orchestration workflow."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    step_index: int = Field(..., ge=0)
    title: str = Field(..., min_length=1, max_length=200)
    step_type: StepType
    server_id: str | None = None
    server_name: str = ""
    tool_name: str = ""
    arguments: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[int] = Field(default_factory=list)
    operation_category: OperationCategory = "uncertain"
    requires_approval: bool = True
    selection_reason: str = ""
    expected_effect: str = ""


class OrchestrationPlan(BaseModel):
    """Validated multi-step execution plan produced by TaskPlanner."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    plan_summary: str = Field(..., min_length=1, max_length=2000)
    required_capabilities: list[str] = Field(default_factory=list)
    missing_capabilities: list[str] = Field(default_factory=list)
    steps: list[OrchestrationStepPlan] = Field(default_factory=list)


class TaskSubmissionRequest(BaseModel):
    """API request payload to submit a natural-language task for orchestration."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    task: str = Field(..., min_length=1, max_length=4000)
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=160)
    project_id: uuid.UUID | None = None
    auto_execute_read_only: bool = True

    @field_validator("provider", "model", mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class TaskApprovalRequest(BaseModel):
    """API request payload to approve or reject a pending task plan."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    approved: bool
    approval_hash: str | None = Field(default=None, max_length=128)
    comment: str | None = Field(default=None, max_length=1000)

    @field_validator("approval_hash", "comment", mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class TaskStepRead(BaseModel):
    """API response DTO representing a persisted orchestration step."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_run_id: uuid.UUID
    step_index: int
    title: str
    step_type: str
    server_id: uuid.UUID | str | None = None
    server_name: str = ""
    tool_name: str = ""
    arguments: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[int] = Field(default_factory=list)
    operation_category: OperationCategory
    requires_approval: bool
    approval_status: ApprovalStatus = "not_required"
    status: TaskStepStatus
    selection_reason: str = ""
    expected_effect: str = ""
    output: dict[str, Any] | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime | None = None


class TaskRunRead(BaseModel):
    """API response DTO representing an orchestrated task run and its steps."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None = None
    user_task: str
    provider: str | None = None
    model: str | None = None
    status: TaskRunStatus
    approval_status: ApprovalStatus = "not_required"
    approval_hash: str | None = None
    plan_summary: str = ""
    required_capabilities: list[str] = Field(default_factory=list)
    missing_capabilities: list[str] = Field(default_factory=list)
    result_summary: str | None = None
    error_message: str | None = None
    steps: list[TaskStepRead] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    completed_at: datetime | None = None
