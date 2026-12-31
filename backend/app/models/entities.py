"""SQLAlchemy 2.0 ORM entities matching the Supabase PostgreSQL schema 1:1."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# Portable JSON column: JSONB on PostgreSQL, JSON on SQLite for isolated tests.
PortableJSON = JSON().with_variant(JSONB(), "postgresql")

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
LOCAL_AGENT_STATUSES = ("online", "offline", "busy")
CONNECTION_STATUSES = ("connected", "disconnected", "unhealthy")
TOOL_DISCOVERY_STATUSES = ("discovered", "stale", "unavailable")
APPROVAL_STATUSES = ("not_required", "pending", "approved", "rejected")
SETUP_PLAN_STATUSES = (
    "draft",
    "needs_information",
    "under_review",
    "approved",
    "rejected",
)
SETUP_COMPLEXITIES = ("low", "medium", "high")
INSTALLATION_METHODS = ("npm", "pypi", "docker", "remote", "unknown")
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
    "cancelled",
    "skipped",
)
AGENT_TASK_STEP_TYPES = ("tool_call", "summarize", "noop")
OPERATION_CATEGORIES = ("read_only", "data_modification", "destructive", "uncertain")


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _sql_in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class Project(Base):
    """User workspace storing goals, prompt context, and lifecycle status."""

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(
            "length(trim(name)) > 0 AND length(name) <= 160",
            name="ck_projects_name_length",
        ),
        CheckConstraint(
            f"project_type IN ({_sql_in(PROJECT_TYPES)})",
            name="ck_projects_project_type",
        ),
        CheckConstraint(
            f"status IN ({_sql_in(PROJECT_STATUSES)})",
            name="ck_projects_status",
        ),
        Index("idx_projects_updated_at", text("updated_at DESC")),
        Index("idx_projects_status", "status"),
        Index("idx_projects_project_type", "project_type"),
        Index("idx_projects_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    project_type: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="general",
        server_default="general",
    )
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="active",
        server_default="active",
    )
    natural_language_prompt: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    development_goal: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )

    integrations: Mapped[list[ProjectIntegration]] = relationship(
        back_populates="project",
        passive_deletes=True,
    )
    execution_jobs: Mapped[list[ExecutionJob]] = relationship(
        back_populates="project",
        passive_deletes=True,
    )
    activity_logs: Mapped[list[ActivityLog]] = relationship(
        back_populates="project",
        passive_deletes=True,
    )
    analyses: Mapped[list[ProjectAnalysis]] = relationship(
        back_populates="project",
        passive_deletes=True,
    )
    recommendations: Mapped[list[ProjectRecommendation]] = relationship(
        back_populates="project",
        passive_deletes=True,
    )
    setup_plans: Mapped[list[SetupPlan]] = relationship(
        back_populates="project",
        passive_deletes=True,
    )
    agent_tasks: Mapped[list[AgentTaskRun]] = relationship(
        back_populates="project",
        passive_deletes=True,
    )


class MCPServer(Base):
    """Global catalog entry for a discoverable MCP server."""

    __tablename__ = "mcp_servers"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_mcp_servers_name_nonempty"),
        CheckConstraint(
            "length(trim(package_name)) > 0",
            name="ck_mcp_servers_package_name_nonempty",
        ),
        CheckConstraint(
            f"runtime IN ({_sql_in(MCP_RUNTIMES)})",
            name="ck_mcp_servers_runtime",
        ),
        CheckConstraint(
            f"transport IN ({_sql_in(MCP_TRANSPORTS)})",
            name="ck_mcp_servers_transport",
        ),
        CheckConstraint(
            f"category IN ({_sql_in(MCP_CATEGORIES)})",
            name="ck_mcp_servers_category",
        ),
        CheckConstraint(
            f"verified_status IN ({_sql_in(MCP_VERIFIED_STATUSES)})",
            name="ck_mcp_servers_verified_status",
        ),
        CheckConstraint(
            "length(trim(registry_source)) > 0",
            name="ck_mcp_servers_registry_source_nonempty",
        ),
        Index("idx_mcp_servers_category", "category"),
        Index("idx_mcp_servers_verified_status", "verified_status"),
        Index("idx_mcp_servers_capabilities_gin", "capabilities", postgresql_using="gin"),
        Index(
            "uq_mcp_servers_registry_identifier",
            "registry_identifier",
            unique=True,
            postgresql_where=text("registry_identifier IS NOT NULL"),
            sqlite_where=text("registry_identifier IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    package_name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    runtime: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="node",
        server_default="node",
    )
    transport: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="stdio",
        server_default="stdio",
    )
    source_url: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    category: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="Development",
        server_default="Development",
    )
    capabilities: Mapped[list[Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    verified_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="unverified",
        server_default="unverified",
    )
    registry_identifier: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    title: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    version: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    repository_url: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    documentation_url: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    install_metadata: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    registry_source: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="catalog_seed",
        server_default="catalog_seed",
    )
    last_discovered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    installations: Mapped[list[Installation]] = relationship(
        back_populates="server",
        passive_deletes=True,
    )
    recommendations: Mapped[list[ProjectRecommendation]] = relationship(
        back_populates="server",
        passive_deletes=True,
    )
    setup_plans: Mapped[list[SetupPlan]] = relationship(
        back_populates="server",
        passive_deletes=True,
    )
    tools: Mapped[list[MCPTool]] = relationship(
        back_populates="server",
        passive_deletes=True,
    )


class Installation(Base):
    """Device-level MCP server installation shared across projects."""

    __tablename__ = "installations"
    __table_args__ = (
        UniqueConstraint("device_id", "server_id", name="uq_installations_device_server"),
        CheckConstraint("length(trim(device_id)) > 0", name="ck_installations_device_id_nonempty"),
        CheckConstraint(
            f"installation_status IN ({_sql_in(INSTALLATION_STATUSES)})",
            name="ck_installations_status",
        ),
        CheckConstraint(
            f"connection_status IN ({_sql_in(CONNECTION_STATUSES)})",
            name="ck_installations_connection_status",
        ),
        CheckConstraint(
            "tools_count >= 0",
            name="ck_installations_tools_count_nonnegative",
        ),
        Index("idx_installations_server_id", "server_id"),
        Index("idx_installations_device_id", "device_id"),
        Index("idx_installations_status", "installation_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    device_id: Mapped[str] = mapped_column(Text, nullable=False)
    server_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mcp_servers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    installation_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="pending",
        server_default="pending",
    )
    installed_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    connection_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="disconnected",
        server_default="disconnected",
    )
    health_message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    last_health_check_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_healthy_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    tools_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    tools_last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    credential_requirements: Mapped[list[dict[str, Any]]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )

    server: Mapped[MCPServer] = relationship(back_populates="installations")
    project_integrations: Mapped[list[ProjectIntegration]] = relationship(
        back_populates="installation",
        passive_deletes=True,
    )
    health_checks: Mapped[list[MCPHealthCheck]] = relationship(
        back_populates="installation",
        passive_deletes=True,
    )
    tools: Mapped[list[MCPTool]] = relationship(
        back_populates="installation",
        passive_deletes=True,
    )


class ProjectIntegration(Base):
    """Links a project to a shared device-level installation with project-scoped settings."""

    __tablename__ = "project_integrations"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "installation_id",
            name="uq_project_integrations_project_installation",
        ),
        CheckConstraint(
            f"configuration_status IN ({_sql_in(INTEGRATION_CONFIGURATION_STATUSES)})",
            name="ck_project_integrations_config_status",
        ),
        Index("idx_project_integrations_project_id", "project_id"),
        Index("idx_project_integrations_installation_id", "installation_id"),
        Index("idx_project_integrations_enabled", "enabled"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Never cascade-delete installations when a project integration or project is deleted.
    installation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("installations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    permissions: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    configuration_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="pending",
        server_default="pending",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )

    project: Mapped[Project] = relationship(back_populates="integrations")
    installation: Mapped[Installation] = relationship(back_populates="project_integrations")


class LocalAgent(Base):
    """Registered local companion agent tracking capabilities and heartbeat state."""

    __tablename__ = "local_agents"
    __table_args__ = (
        CheckConstraint("length(trim(id)) > 0", name="ck_local_agents_id_nonempty"),
        CheckConstraint(
            f"status IN ({_sql_in(LOCAL_AGENT_STATUSES)})",
            name="ck_local_agents_status",
        ),
        Index("idx_local_agents_status", "status"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="offline",
        server_default="offline",
    )
    agent_version: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    os_info: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    capabilities: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    connected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )

    execution_jobs: Mapped[list[ExecutionJob]] = relationship(
        back_populates="agent",
        passive_deletes=True,
    )


class ExecutionJob(Base):
    """Historical and queued execution job metadata (retained with NULL project_id on delete)."""

    __tablename__ = "execution_jobs"
    __table_args__ = (
        CheckConstraint(f"job_type IN ({_sql_in(JOB_TYPES)})", name="ck_execution_jobs_job_type"),
        CheckConstraint(f"status IN ({_sql_in(JOB_STATUSES)})", name="ck_execution_jobs_status"),
        CheckConstraint(
            f"approval_status IN ({_sql_in(APPROVAL_STATUSES)})",
            name="ck_execution_jobs_approval_status",
        ),
        CheckConstraint(
            "progress_pct >= 0 AND progress_pct <= 100",
            name="ck_execution_jobs_progress_pct",
        ),
        Index("idx_execution_jobs_project_id", "project_id"),
        Index("idx_execution_jobs_setup_plan_id", "setup_plan_id"),
        Index("idx_execution_jobs_server_id", "server_id"),
        Index("idx_execution_jobs_agent_id", "agent_id"),
        Index("idx_execution_jobs_status", "status"),
        Index("idx_execution_jobs_created_at", text("created_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
    )
    setup_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("setup_plans.id", ondelete="SET NULL"),
        nullable=True,
    )
    server_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mcp_servers.id", ondelete="SET NULL"),
        nullable=True,
    )
    agent_id: Mapped[str | None] = mapped_column(
        Text,
        ForeignKey("local_agents.id", ondelete="SET NULL"),
        nullable=True,
    )
    job_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="queued",
        server_default="queued",
    )
    approval_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="pending",
        server_default="pending",
    )
    current_step: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    progress_pct: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    logs: Mapped[list[dict[str, Any]]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    error_message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    result: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )

    project: Mapped[Project | None] = relationship(back_populates="execution_jobs")
    agent: Mapped[LocalAgent | None] = relationship(back_populates="execution_jobs")
    setup_plan: Mapped[SetupPlan | None] = relationship("SetupPlan")
    server: Mapped[MCPServer | None] = relationship("MCPServer")


class ActivityLog(Base):
    """Append-only audit trail retained with NULL project_id if a project is deleted."""

    __tablename__ = "activity_logs"
    __table_args__ = (
        CheckConstraint(
            "length(trim(event_type)) > 0",
            name="ck_activity_logs_event_type_nonempty",
        ),
        Index("idx_activity_logs_project_id", "project_id"),
        Index("idx_activity_logs_event_type", "event_type"),
        Index("idx_activity_logs_created_at", text("created_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    project: Mapped[Project | None] = relationship(back_populates="activity_logs")


class ProjectAnalysis(Base):
    """Structured AI requirement analysis persisted for a project workspace."""

    __tablename__ = "project_analyses"
    __table_args__ = (
        CheckConstraint(
            "length(trim(provider)) > 0",
            name="ck_project_analyses_provider_nonempty",
        ),
        CheckConstraint(
            "length(trim(model_name)) > 0",
            name="ck_project_analyses_model_name_nonempty",
        ),
        Index("idx_project_analyses_project_id", "project_id"),
        Index("idx_project_analyses_created_at", text("created_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    analysis: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    project: Mapped[Project] = relationship(back_populates="analyses")
    recommendations: Mapped[list[ProjectRecommendation]] = relationship(
        back_populates="analysis",
        passive_deletes=True,
    )
    setup_plans: Mapped[list[SetupPlan]] = relationship(
        back_populates="analysis",
        passive_deletes=True,
    )


class ProjectRecommendation(Base):
    """Ranked, explainable MCP server recommendation persisted for a project."""

    __tablename__ = "project_recommendations"
    __table_args__ = (
        CheckConstraint(
            "score >= 0 AND score <= 100",
            name="ck_project_recommendations_score_range",
        ),
        CheckConstraint(
            "rank >= 1",
            name="ck_project_recommendations_rank_positive",
        ),
        CheckConstraint(
            f"match_type IN ({_sql_in(MCP_MATCH_TYPES)})",
            name="ck_project_recommendations_match_type",
        ),
        Index("idx_project_recommendations_project_rank", "project_id", "rank"),
        Index("idx_project_recommendations_analysis_id", "analysis_id"),
        Index("idx_project_recommendations_server_id", "server_id"),
        Index("idx_project_recommendations_created_at", text("created_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("project_analyses.id", ondelete="SET NULL"),
        nullable=True,
    )
    server_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mcp_servers.id", ondelete="CASCADE"),
        nullable=False,
    )
    score: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )
    rank: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    match_type: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="partial",
        server_default="partial",
    )
    matched_capabilities: Mapped[list[str]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    missing_capabilities: Mapped[list[str]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    score_breakdown: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    explanation: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    project: Mapped[Project] = relationship(back_populates="recommendations")
    analysis: Mapped[ProjectAnalysis | None] = relationship(back_populates="recommendations")
    server: Mapped[MCPServer] = relationship(back_populates="recommendations")


class SetupPlan(Base):
    """Validated, read-only MCP setup plan and human approval record per project/server."""

    __tablename__ = "setup_plans"
    __table_args__ = (
        UniqueConstraint("project_id", "server_id", name="uq_setup_plans_project_server"),
        CheckConstraint(
            f"status IN ({_sql_in(SETUP_PLAN_STATUSES)})",
            name="ck_setup_plans_status",
        ),
        CheckConstraint(
            f"setup_complexity IN ({_sql_in(SETUP_COMPLEXITIES)})",
            name="ck_setup_plans_complexity",
        ),
        CheckConstraint(
            f"installation_method IN ({_sql_in(INSTALLATION_METHODS)})",
            name="ck_setup_plans_installation_method",
        ),
        Index("idx_setup_plans_project_id", "project_id"),
        Index("idx_setup_plans_status", "status"),
        Index("idx_setup_plans_updated_at", text("updated_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    server_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mcp_servers.id", ondelete="CASCADE"),
        nullable=False,
    )
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("project_analyses.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="draft",
        server_default="draft",
    )
    setup_complexity: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="medium",
        server_default="medium",
    )
    installation_method: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="unknown",
        server_default="unknown",
    )
    plan_data: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    user_config: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    approval_history: Mapped[list[dict[str, Any]]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    approval_notes: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    rejected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )

    project: Mapped[Project] = relationship(back_populates="setup_plans")
    server: Mapped[MCPServer] = relationship(back_populates="setup_plans")
    analysis: Mapped[ProjectAnalysis | None] = relationship(back_populates="setup_plans")


class MCPHealthCheck(Base):
    """Append-only history of MCP server connectivity and health check probes."""

    __tablename__ = "mcp_health_checks"
    __table_args__ = (
        CheckConstraint(
            f"connection_status IN ({_sql_in(CONNECTION_STATUSES)})",
            name="ck_mcp_health_checks_connection_status",
        ),
        CheckConstraint(
            "latency_ms IS NULL OR latency_ms >= 0",
            name="ck_mcp_health_checks_latency_nonnegative",
        ),
        Index(
            "idx_mcp_health_checks_installation_checked",
            "installation_id",
            text("checked_at DESC"),
        ),
        Index("idx_mcp_health_checks_connection_status", "connection_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    installation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("installations.id", ondelete="CASCADE"),
        nullable=False,
    )
    agent_id: Mapped[str | None] = mapped_column(
        Text,
        ForeignKey("local_agents.id", ondelete="SET NULL"),
        nullable=True,
    )
    connection_status: Mapped[str] = mapped_column(Text, nullable=False)
    transport: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    initialized_ok: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    installation: Mapped[Installation] = relationship(back_populates="health_checks")
    agent: Mapped[LocalAgent | None] = relationship("LocalAgent")


class MCPTool(Base):
    """Discovered MCP tool metadata and input JSON schema per server."""

    __tablename__ = "mcp_tools"
    __table_args__ = (
        UniqueConstraint("server_id", "tool_name", name="uq_mcp_tools_server_tool"),
        CheckConstraint("length(trim(tool_name)) > 0", name="ck_mcp_tools_tool_name_nonempty"),
        CheckConstraint(
            f"discovery_status IN ({_sql_in(TOOL_DISCOVERY_STATUSES)})",
            name="ck_mcp_tools_discovery_status",
        ),
        Index("idx_mcp_tools_server_id", "server_id"),
        Index("idx_mcp_tools_installation_id", "installation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    server_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mcp_servers.id", ondelete="CASCADE"),
        nullable=False,
    )
    installation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("installations.id", ondelete="SET NULL"),
        nullable=True,
    )
    tool_name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    input_schema: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    discovery_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="discovered",
        server_default="discovered",
    )
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )

    server: Mapped[MCPServer] = relationship(back_populates="tools")
    installation: Mapped[Installation | None] = relationship(back_populates="tools")


class AgentTaskRun(Base):
    """Multi-step AI orchestration run with approval gating and summary."""

    __tablename__ = "agent_task_runs"
    __table_args__ = (
        CheckConstraint(
            "length(trim(user_task)) > 0",
            name="ck_agent_task_runs_user_task_nonempty",
        ),
        CheckConstraint(
            f"status IN ({_sql_in(AGENT_TASK_RUN_STATUSES)})",
            name="ck_agent_task_runs_status",
        ),
        CheckConstraint(
            f"approval_status IN ({_sql_in(APPROVAL_STATUSES)})",
            name="ck_agent_task_runs_approval_status",
        ),
        CheckConstraint(
            "current_step_index >= 0",
            name="ck_agent_task_runs_current_step_nonnegative",
        ),
        Index(
            "idx_agent_task_runs_project_created",
            "project_id",
            text("created_at DESC"),
        ),
        Index("idx_agent_task_runs_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_task: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="pending",
        server_default="pending",
    )
    provider: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    model_name: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    plan_summary: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    execution_plan: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    approval_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="pending",
        server_default="pending",
    )
    approved_snapshot_hash: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    approval_notes: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_step_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    final_summary: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )

    project: Mapped[Project] = relationship(back_populates="agent_tasks")
    steps: Mapped[list[AgentTaskStep]] = relationship(
        back_populates="run",
        order_by="AgentTaskStep.step_index",
        passive_deletes=True,
    )


class AgentTaskStep(Base):
    """Single ordered step within an AgentTaskRun."""

    __tablename__ = "agent_task_steps"
    __table_args__ = (
        UniqueConstraint("run_id", "step_index", name="uq_agent_task_steps_run_step"),
        CheckConstraint("step_index >= 1", name="ck_agent_task_steps_step_index_positive"),
        CheckConstraint(
            f"step_type IN ({_sql_in(AGENT_TASK_STEP_TYPES)})",
            name="ck_agent_task_steps_step_type",
        ),
        CheckConstraint(
            f"operation_category IN ({_sql_in(OPERATION_CATEGORIES)})",
            name="ck_agent_task_steps_operation_category",
        ),
        CheckConstraint(
            f"approval_status IN ({_sql_in(APPROVAL_STATUSES)})",
            name="ck_agent_task_steps_approval_status",
        ),
        CheckConstraint(
            f"status IN ({_sql_in(AGENT_TASK_STEP_STATUSES)})",
            name="ck_agent_task_steps_status",
        ),
        Index("idx_agent_task_steps_run_step", "run_id", "step_index"),
        Index("idx_agent_task_steps_server_id", "server_id"),
        Index("idx_agent_task_steps_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("agent_task_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    step_type: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="tool_call",
        server_default="tool_call",
    )
    server_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mcp_servers.id", ondelete="SET NULL"),
        nullable=True,
    )
    tool_name: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    arguments: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    depends_on: Mapped[list[int]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    operation_category: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="uncertain",
        server_default="uncertain",
    )
    requires_approval: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    approval_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="pending",
        server_default="pending",
    )
    selection_reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    expected_effect: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="pending",
        server_default="pending",
    )
    output_data: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    raw_text_output: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    error_message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )

    run: Mapped[AgentTaskRun] = relationship(back_populates="steps")
    server: Mapped[MCPServer | None] = relationship("MCPServer")
