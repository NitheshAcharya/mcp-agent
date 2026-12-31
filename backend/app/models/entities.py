"""Pure-Python in-memory domain entities for session-only storage (no database ORM)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

PROJECT_TYPES = (
    "general",
    "web_app",
    "backend_api",
    "data_pipeline",
    "design_system",
    "automation",
    "cli_tool",
)
PROJECT_STATUSES = ("draft", "active", "archived")
MCP_RUNTIMES = ("node", "python", "docker", "binary", "remote")
MCP_TRANSPORTS = ("stdio", "http-sse", "streamable-http")
MCP_CATEGORIES = ("Development", "Database", "Design", "Productivity")
MCP_VERIFIED_STATUSES = ("verified", "community", "unverified", "deprecated")
MCP_MATCH_TYPES = ("full", "partial")
INSTALLATION_STATUSES = ("pending", "installed", "failed", "uninstalled", "outdated")
INTEGRATION_CONFIGURATION_STATUSES = (
    "pending",
    "configured",
    "needs_attention",
    "disabled",
)
JOB_TYPES = (
    "requirement_analysis",
    "mcp_discovery",
    "setup_plan",
    "installation",
    "config_sync",
    "health_check",
)
JOB_STATUSES = (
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
)
APPROVAL_STATUSES = ("not_required", "pending", "approved", "rejected")
LOCAL_AGENT_STATUSES = ("online", "offline", "busy")
SETUP_PLAN_STATUSES = (
    "draft",
    "needs_information",
    "under_review",
    "approved",
    "rejected",
)
SETUP_COMPLEXITY_LEVELS = ("low", "medium", "high")
SETUP_COMPLEXITIES = SETUP_COMPLEXITY_LEVELS
SETUP_INSTALLATION_METHODS = ("npm", "pypi", "docker", "remote", "unknown")
INSTALLATION_METHODS = SETUP_INSTALLATION_METHODS
CONNECTION_STATUSES = ("connected", "disconnected", "unhealthy")
TOOL_DISCOVERY_STATUSES = ("discovered", "stale", "unavailable")
AGENT_TASK_RUN_STATUSES = (
    "pending",
    "planning",
    "awaiting_approval",
    "running",
    "completed",
    "failed",
    "cancelled",
)
AGENT_TASK_STEP_STATUSES = (
    "pending",
    "awaiting_approval",
    "running",
    "completed",
    "failed",
    "skipped",
    "cancelled",
)
AGENT_TASK_STEP_TYPES = ("mcp_tool", "analysis", "summary")
OPERATION_CATEGORIES = ("read_only", "data_modification", "destructive", "uncertain")


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class Project:
    name: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    description: str = ""
    project_type: str = "general"
    status: str = "active"
    natural_language_prompt: str = ""
    development_goal: str = ""
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)


@dataclass
class MCPServer:
    name: str
    package_name: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    description: str = ""
    runtime: str = "node"
    transport: str = "stdio"
    source_url: str = ""
    category: str = "Development"
    capabilities: list[str] = field(default_factory=list)
    verified_status: str = "unverified"
    registry_identifier: str | None = None
    title: str = ""
    version: str = ""
    repository_url: str = ""
    documentation_url: str = ""
    install_metadata: dict[str, Any] = field(default_factory=dict)
    registry_source: str = "catalog"
    last_discovered_at: datetime | None = None
    created_at: datetime = field(default_factory=_utcnow)


@dataclass
class Installation:
    device_id: str
    server_id: uuid.UUID
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    installation_status: str = "pending"
    installed_version: str = ""
    connection_status: str = "disconnected"
    health_message: str = ""
    last_health_check_at: datetime | None = None
    last_healthy_at: datetime | None = None
    tools_last_synced_at: datetime | None = None
    credential_requirements: list[dict[str, Any]] = field(default_factory=list)
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)
    server: MCPServer | None = None


@dataclass
class ProjectIntegration:
    project_id: uuid.UUID
    installation_id: uuid.UUID
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    enabled: bool = True
    configuration_status: str = "pending"
    permissions: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)
    installation: Installation | None = None


@dataclass
class LocalAgent:
    id: str
    name: str = ""
    status: str = "offline"
    agent_version: str = ""
    os_info: str = ""
    capabilities: dict[str, Any] = field(default_factory=dict)
    last_heartbeat_at: datetime | None = None
    connected_at: datetime | None = None
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)


@dataclass
class ExecutionJob:
    job_type: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    project_id: uuid.UUID | None = None
    setup_plan_id: uuid.UUID | None = None
    server_id: uuid.UUID | None = None
    agent_id: str | None = None
    status: str = "pending"
    approval_status: str = "not_required"
    current_step: str = ""
    progress_pct: int = 0
    logs: list[dict[str, Any]] = field(default_factory=list)
    error_message: str = ""
    started_at: datetime | None = None
    completed_at: datetime | None = None
    result: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)


@dataclass
class ActivityLog:
    event_type: str
    description: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    project_id: uuid.UUID | None = None
    metadata_: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=_utcnow)


@dataclass
class ProjectAnalysis:
    project_id: uuid.UUID
    provider: str
    model_name: str
    analysis: dict[str, Any]
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    created_at: datetime = field(default_factory=_utcnow)


@dataclass
class ProjectRecommendation:
    project_id: uuid.UUID
    server_id: uuid.UUID
    rank: int
    score: float
    match_type: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    analysis_id: uuid.UUID | None = None
    matched_capabilities: list[str] = field(default_factory=list)
    missing_capabilities: list[str] = field(default_factory=list)
    score_breakdown: dict[str, Any] = field(default_factory=dict)
    explanation: str = ""
    created_at: datetime = field(default_factory=_utcnow)
    server: MCPServer | None = None


@dataclass
class SetupPlan:
    project_id: uuid.UUID
    server_id: uuid.UUID
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    analysis_id: uuid.UUID | None = None
    status: str = "draft"
    setup_complexity: str = "medium"
    installation_method: str = "unknown"
    plan_data: dict[str, Any] = field(default_factory=dict)
    user_config: dict[str, Any] = field(default_factory=dict)
    approval_history: list[dict[str, Any]] = field(default_factory=list)
    approval_notes: str = ""
    approved_at: datetime | None = None
    rejected_at: datetime | None = None
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)
    server: MCPServer | None = None


@dataclass
class MCPHealthCheck:
    installation_id: uuid.UUID
    connection_status: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    agent_id: str | None = None
    transport: str = ""
    latency_ms: int | None = None
    initialized_ok: bool = False
    error_message: str = ""
    checked_at: datetime = field(default_factory=_utcnow)


@dataclass
class MCPTool:
    server_id: uuid.UUID
    tool_name: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    installation_id: uuid.UUID | None = None
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)
    discovery_status: str = "discovered"
    discovered_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)


@dataclass
class AgentTaskRun:
    project_id: uuid.UUID
    user_task: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    provider: str = ""
    model_name: str = ""
    status: str = "pending"
    approval_status: str = "not_required"
    approved_snapshot_hash: str | None = None
    plan_summary: str = ""
    execution_plan: dict[str, Any] = field(default_factory=dict)
    final_summary: str = ""
    error_message: str = ""
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)
    steps: list[AgentTaskStep] = field(default_factory=list)


@dataclass
class AgentTaskStep:
    run_id: uuid.UUID
    step_index: int
    title: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    step_type: str = "mcp_tool"
    server_id: uuid.UUID | None = None
    tool_name: str = ""
    operation_category: str = "uncertain"
    requires_approval: bool = True
    approval_status: str = "not_required"
    depends_on: list[int] = field(default_factory=list)
    arguments: dict[str, Any] = field(default_factory=dict)
    selection_reason: str = ""
    expected_effect: str = ""
    status: str = "pending"
    output_data: dict[str, Any] = field(default_factory=dict)
    raw_text_output: str = ""
    error_message: str = ""
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)
    server: MCPServer | None = None
