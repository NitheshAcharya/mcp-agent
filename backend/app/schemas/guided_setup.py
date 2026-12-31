"""Pydantic schemas for the beginner-friendly Guided Setup & Automation flow."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ai.schemas.analysis import ProjectAnalysisRead
from app.schemas.jobs import ExecutionJobRead
from app.schemas.mcp_health import McpToolRead
from app.schemas.projects import ProjectRead
from app.schemas.setup_plans import SetupPlanRead

GuidedStage = Literal[
    "installing",
    "configuring",
    "verifying",
    "discovering_tools",
    "ready",
    "failed",
    "cancelled",
]


class GuidedRecoveryHint(BaseModel):
    """Actionable, plain-English recovery suggestion for a common setup issue."""

    title: str
    description: str
    action_type: Literal[
        "start_local_agent",
        "install_runtime",
        "configure_ai",
        "enter_credentials",
        "retry",
        "check_network",
    ] = "retry"
    command_hint: str | None = None


class GuidedEnvironmentReadiness(BaseModel):
    """Snapshot of AI provider, Local Companion Agent, and local runtime readiness."""

    ai_ready: bool
    ai_provider: str | None = None
    ai_model: str | None = None
    ai_message: str
    local_agent_connected: bool
    local_agent_id: str | None = None
    local_agent_name: str | None = None
    default_target_client: str = "claude_desktop"
    available_runtimes: dict[str, bool] = Field(default_factory=dict)
    keyring_available: bool = False
    recovery_hints: list[GuidedRecoveryHint] = Field(default_factory=list)


class GuidedStartRequest(BaseModel):
    """Natural-language request to start a guided integration workflow."""

    model_config = ConfigDict(extra="forbid")

    goal: str = Field(..., min_length=3, max_length=2000)
    project_id: uuid.UUID | None = None
    provider: str | None = None
    model: str | None = None

    @field_validator("goal", mode="before")
    @classmethod
    def _strip_goal(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class GuidedRecommendationItem(BaseModel):
    """Beginner-friendly MCP recommendation card with plain-English rationale."""

    server_id: uuid.UUID
    name: str
    title: str
    description: str
    category: str
    verified: bool
    score: int
    match_level: Literal["strong", "good", "partial"]
    why_recommended: str
    matched_capabilities: list[str] = Field(default_factory=list)
    missing_capabilities: list[str] = Field(default_factory=list)
    installation_method: str
    is_recommended_pick: bool = False
    already_installed: bool = False
    already_connected: bool = False


class GuidedStartResponse(BaseModel):
    """Combined analysis, discovery, and environment readiness for Step 2."""

    project: ProjectRead
    plain_english_understanding: str
    detected_capabilities: list[str] = Field(default_factory=list)
    analysis: ProjectAnalysisRead
    recommendations: list[GuidedRecommendationItem] = Field(default_factory=list)
    environment: GuidedEnvironmentReadiness
    warnings: list[str] = Field(default_factory=list)


class GuidedPrepareRequest(BaseModel):
    """Request to prepare an integration for review (Steps 3 & 4)."""

    model_config = ConfigDict(extra="forbid")

    project_id: uuid.UUID
    server_id: uuid.UUID


class GuidedPrerequisiteItem(BaseModel):
    """Single automated prerequisite check result."""

    name: str
    satisfied: bool
    required: bool = True
    detail: str
    recovery_hint: str | None = None


class GuidedRequirementField(BaseModel):
    """Minimal user input needed (or already satisfied) before installation."""

    key: str
    label: str
    description: str
    field_type: Literal["secret", "string", "path_list", "url", "boolean", "number"]
    required: bool = True
    is_secret: bool = False
    already_configured: bool = False
    default_value: Any = None
    help_text: str = ""
    placeholder: str = ""


class GuidedPermissionSummary(BaseModel):
    """Plain-English explanation of what an integration can access."""

    plain_summary: str
    risk_level: Literal["low", "medium", "high"] = "low"
    technical_name: str = ""


class GuidedPrepareResponse(BaseModel):
    """Prepared setup plan, prerequisite checks, minimal inputs, and permissions."""

    project_id: uuid.UUID
    server_id: uuid.UUID
    server_name: str
    server_title: str
    category: str
    verified: bool
    plan: SetupPlanRead
    installation_method: str
    target_client: str
    prerequisites_ok: bool
    prerequisites: list[GuidedPrerequisiteItem] = Field(default_factory=list)
    required_inputs: list[GuidedRequirementField] = Field(default_factory=list)
    already_satisfied_count: int = 0
    permissions: list[GuidedPermissionSummary] = Field(default_factory=list)
    security_summary: str
    ready_for_approval: bool
    recovery_hints: list[GuidedRecoveryHint] = Field(default_factory=list)


class GuidedInstallRequest(BaseModel):
    """Explicit user approval + minimal inputs to install and configure."""

    model_config = ConfigDict(extra="forbid")

    project_id: uuid.UUID
    plan_id: uuid.UUID
    non_secret_config: dict[str, Any] = Field(default_factory=dict)
    credentials: dict[str, str] = Field(default_factory=dict, repr=False)
    target_client: str | None = Field(default=None, max_length=64)
    approved: bool = True


class GuidedInstallResponse(BaseModel):
    """Response returned when guided installation starts."""

    job: ExecutionJobRead
    plan: SetupPlanRead
    credentials_saved: list[str] = Field(default_factory=list)
    stage: GuidedStage = "installing"
    message: str


class GuidedStatusResponse(BaseModel):
    """Unified progress, auto-verification, and tool discovery status."""

    job: ExecutionJobRead
    stage: GuidedStage
    progress_percent: int
    plain_message: str
    health_status: str | None = None
    tools_discovered_count: int = 0
    tools: list[McpToolRead] = Field(default_factory=list)
    recovery_hints: list[GuidedRecoveryHint] = Field(default_factory=list)
    error: str | None = None
