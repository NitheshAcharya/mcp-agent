"""Thread-safe, session-isolated in-memory store for Universal MCP Agent."""

from __future__ import annotations

import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import RLock
from typing import Any, Self

from app.models.entities import (
    ActivityLog,
    AgentTaskRun,
    AgentTaskStep,
    ExecutionJob,
    Installation,
    LocalAgent,
    MCPHealthCheck,
    MCPServer,
    MCPTool,
    Project,
    ProjectAnalysis,
    ProjectIntegration,
    ProjectRecommendation,
    SetupPlan,
)

active_session_id: ContextVar[str] = ContextVar("active_session_id", default="default")


def get_current_session_id() -> str:
    return active_session_id.get() or "default"


@dataclass
class SessionWorkspace:
    """Isolated temporary data belonging to a single browser/API session."""

    projects: dict[uuid.UUID, Project] = field(default_factory=dict)
    analyses: dict[uuid.UUID, ProjectAnalysis] = field(default_factory=dict)
    recommendations: dict[uuid.UUID, ProjectRecommendation] = field(default_factory=dict)
    setup_plans: dict[uuid.UUID, SetupPlan] = field(default_factory=dict)
    project_integrations: dict[uuid.UUID, ProjectIntegration] = field(default_factory=dict)
    execution_jobs: dict[uuid.UUID, ExecutionJob] = field(default_factory=dict)
    activity_logs: dict[uuid.UUID, ActivityLog] = field(default_factory=dict)
    agent_task_runs: dict[uuid.UUID, AgentTaskRun] = field(default_factory=dict)
    agent_task_steps: dict[uuid.UUID, AgentTaskStep] = field(default_factory=dict)


class MemoryStore:
    """In-memory store separating per-session workspace data from runtime/catalog state."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._sessions: dict[str, SessionWorkspace] = {}
        self.mcp_servers: dict[uuid.UUID, MCPServer] = {}
        self.local_agents: dict[str, LocalAgent] = {}
        self.installations: dict[uuid.UUID, Installation] = {}
        self.mcp_health_checks: dict[uuid.UUID, MCPHealthCheck] = {}
        self.mcp_tools: dict[uuid.UUID, MCPTool] = {}
        self._seed_default_catalog()

    def _seed_default_catalog(self) -> None:
        from app.db.seed_catalog import DEFAULT_CATALOG

        for item in DEFAULT_CATALOG:
            server = MCPServer(id=uuid.uuid4(), **item)
            self.mcp_servers[server.id] = server

    def get_workspace(self, session_id: str | None = None) -> SessionWorkspace:
        sid = (session_id or get_current_session_id()).strip() or "default"
        with self._lock:
            ws = self._sessions.get(sid)
            if ws is None:
                ws = SessionWorkspace()
                self._sessions[sid] = ws
            return ws

    def find_execution_job_global(self, job_id: uuid.UUID) -> tuple[SessionWorkspace | None, ExecutionJob | None]:
        """Locate an execution job across sessions (used by Local Agent WS callbacks)."""
        with self._lock:
            for ws in self._sessions.values():
                job = ws.execution_jobs.get(job_id)
                if job is not None:
                    return ws, job
        return None, None

    def clear_session(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def reset(self, *, seed_catalog: bool = True) -> None:
        """Clear all in-memory session and runtime state (simulates backend restart)."""
        with self._lock:
            self._sessions.clear()
            self.mcp_servers.clear()
            self.local_agents.clear()
            self.installations.clear()
            self.mcp_health_checks.clear()
            self.mcp_tools.clear()
            if seed_catalog:
                self._seed_default_catalog()


_store = MemoryStore()


def get_memory_store() -> MemoryStore:
    return _store


def reset_memory_store(*, seed_catalog: bool = True) -> None:
    _store.reset(seed_catalog=seed_catalog)


class MemorySession:
    """Lightweight session handle preserving SQLAlchemy-like add/get/commit ergonomics."""

    def __init__(self, store: MemoryStore | None = None, session_id: str | None = None) -> None:
        self.store = store or get_memory_store()
        self._explicit_session_id = session_id

    @property
    def session_id(self) -> str:
        return self._explicit_session_id or get_current_session_id()

    @property
    def workspace(self) -> SessionWorkspace:
        return self.store.get_workspace(self.session_id)

    def add(self, obj: Any) -> None:
        ws = self.workspace
        if isinstance(obj, Project):
            ws.projects[obj.id] = obj
        elif isinstance(obj, MCPServer):
            self.store.mcp_servers[obj.id] = obj
        elif isinstance(obj, Installation):
            if obj.server is None:
                obj.server = self.store.mcp_servers.get(obj.server_id)
            self.store.installations[obj.id] = obj
        elif isinstance(obj, ProjectIntegration):
            if obj.installation is None:
                obj.installation = self.store.installations.get(obj.installation_id)
            ws.project_integrations[obj.id] = obj
        elif isinstance(obj, LocalAgent):
            self.store.local_agents[obj.id] = obj
        elif isinstance(obj, ExecutionJob):
            ws.execution_jobs[obj.id] = obj
        elif isinstance(obj, ActivityLog):
            ws.activity_logs[obj.id] = obj
        elif isinstance(obj, ProjectAnalysis):
            ws.analyses[obj.id] = obj
        elif isinstance(obj, ProjectRecommendation):
            if obj.server is None:
                obj.server = self.store.mcp_servers.get(obj.server_id)
            ws.recommendations[obj.id] = obj
        elif isinstance(obj, SetupPlan):
            if obj.server is None:
                obj.server = self.store.mcp_servers.get(obj.server_id)
            ws.setup_plans[obj.id] = obj
        elif isinstance(obj, MCPHealthCheck):
            self.store.mcp_health_checks[obj.id] = obj
        elif isinstance(obj, MCPTool):
            self.store.mcp_tools[obj.id] = obj
        elif isinstance(obj, AgentTaskRun):
            ws.agent_task_runs[obj.id] = obj
            for step in obj.steps:
                ws.agent_task_steps[step.id] = step
        elif isinstance(obj, AgentTaskStep):
            if obj.server is None and obj.server_id is not None:
                obj.server = self.store.mcp_servers.get(obj.server_id)
            ws.agent_task_steps[obj.id] = obj
            parent = ws.agent_task_runs.get(obj.run_id)
            if parent is not None and obj not in parent.steps:
                parent.steps.append(obj)

    def get(self, model_cls: type[Any], pk: Any) -> Any:
        ws = self.workspace
        if model_cls is Project:
            return ws.projects.get(pk)
        if model_cls is MCPServer:
            return self.store.mcp_servers.get(pk)
        if model_cls is Installation:
            return self.store.installations.get(pk)
        if model_cls is ProjectIntegration:
            return ws.project_integrations.get(pk)
        if model_cls is LocalAgent:
            return self.store.local_agents.get(pk)
        if model_cls is ExecutionJob:
            return ws.execution_jobs.get(pk)
        if model_cls is ActivityLog:
            return ws.activity_logs.get(pk)
        if model_cls is ProjectAnalysis:
            return ws.analyses.get(pk)
        if model_cls is ProjectRecommendation:
            return ws.recommendations.get(pk)
        if model_cls is SetupPlan:
            return ws.setup_plans.get(pk)
        if model_cls is MCPHealthCheck:
            return self.store.mcp_health_checks.get(pk)
        if model_cls is MCPTool:
            return self.store.mcp_tools.get(pk)
        if model_cls is AgentTaskRun:
            return ws.agent_task_runs.get(pk)
        if model_cls is AgentTaskStep:
            return ws.agent_task_steps.get(pk)
        return None

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None

    def refresh(self, _obj: Any) -> None:
        return None

    def expire_all(self) -> None:
        return None

    def close(self) -> None:
        return None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        return None
