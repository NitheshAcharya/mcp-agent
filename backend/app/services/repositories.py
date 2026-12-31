"""Session-isolated in-memory repository layer (no persistent database)."""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.core.errors import BadRequestError, ResourceNotFoundError
from app.db.session import Session
from app.models.entities import (
    MCP_CATEGORIES,
    MCP_RUNTIMES,
    MCP_TRANSPORTS,
    MCP_VERIFIED_STATUSES,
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
from app.schemas.integrations import ProjectIntegrationUpdate
from app.schemas.projects import ProjectCreate, ProjectStatus, ProjectType, ProjectUpdate


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _to_mapping(payload: Mapping[str, Any] | Any, *, exclude_unset: bool = False) -> dict[str, Any]:
    if isinstance(payload, Mapping):
        return dict(payload)
    if hasattr(payload, "model_dump"):
        return dict(payload.model_dump(exclude_unset=exclude_unset))
    raise TypeError(f"Unsupported payload type: {type(payload)!r}")


def _normalize_uuid(value: uuid.UUID | str, label: str) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value).strip())
    except ValueError:
        raise BadRequestError(f"Invalid {label} ID '{value}'.") from None


def _record_activity(
    db: Session,
    *,
    event_type: str,
    description: str,
    project_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> ActivityLog:
    entry = ActivityLog(
        id=uuid.uuid4(),
        project_id=project_id,
        event_type=event_type,
        description=description,
        metadata_=dict(metadata or {}),
        created_at=_utcnow(),
    )
    db.workspace.activity_logs[entry.id] = entry
    return entry


def list_projects(
    db: Session,
    *,
    status: ProjectStatus | None = None,
    project_type: ProjectType | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Project]:
    items = list(db.workspace.projects.values())
    if status is not None:
        items = [p for p in items if p.status == status]
    if project_type is not None:
        items = [p for p in items if p.project_type == project_type]
    items.sort(key=lambda p: p.updated_at, reverse=True)
    return items[offset : offset + limit]


def get_project(db: Session, project_id: uuid.UUID | str) -> Project:
    pid = _normalize_uuid(project_id, "project")
    project = db.workspace.projects.get(pid)
    if project is None:
        raise ResourceNotFoundError(f"Project '{pid}' was not found.")
    return project


def create_project(db: Session, payload: ProjectCreate | Mapping[str, Any]) -> Project:
    fields = _to_mapping(payload)
    now = _utcnow()
    project = Project(
        id=uuid.uuid4(),
        name=fields["name"],
        description=fields.get("description", ""),
        project_type=fields.get("project_type", "general"),
        status=fields.get("status", "active"),
        natural_language_prompt=fields.get("natural_language_prompt", ""),
        development_goal=fields.get("development_goal", ""),
        created_at=now,
        updated_at=now,
    )
    db.workspace.projects[project.id] = project
    _record_activity(
        db,
        project_id=project.id,
        event_type="project_created",
        description=f"Created project '{project.name}'.",
        metadata={"project_type": project.project_type, "status": project.status},
    )
    return project


def update_project(
    db: Session,
    project_id: uuid.UUID | str,
    payload: ProjectUpdate | Mapping[str, Any],
) -> Project:
    project = get_project(db, project_id)
    updates = _to_mapping(payload, exclude_unset=True)
    for field_name, value in updates.items():
        setattr(project, field_name, value)
    project.updated_at = _utcnow()
    _record_activity(
        db,
        project_id=project.id,
        event_type="project_updated",
        description=f"Updated project '{project.name}'.",
        metadata={"updated_fields": sorted(updates.keys())},
    )
    return project


def delete_project(db: Session, project_id: uuid.UUID | str) -> None:
    project = get_project(db, project_id)
    ws = db.workspace
    pid = project.id
    ws.projects.pop(pid, None)
    for key in [k for k, v in ws.analyses.items() if v.project_id == pid]:
        ws.analyses.pop(key, None)
    for key in [k for k, v in ws.recommendations.items() if v.project_id == pid]:
        ws.recommendations.pop(key, None)
    for key in [k for k, v in ws.setup_plans.items() if v.project_id == pid]:
        ws.setup_plans.pop(key, None)
    for key in [k for k, v in ws.project_integrations.items() if v.project_id == pid]:
        ws.project_integrations.pop(key, None)
    for job in ws.execution_jobs.values():
        if job.project_id == pid:
            job.project_id = None
    for log in ws.activity_logs.values():
        if log.project_id == pid:
            log.project_id = None
    for key in [k for k, v in ws.agent_task_runs.items() if v.project_id == pid]:
        run = ws.agent_task_runs.pop(key, None)
        if run is not None:
            for step in run.steps:
                ws.agent_task_steps.pop(step.id, None)
    _record_activity(
        db,
        project_id=None,
        event_type="project_deleted",
        description=f"Deleted project '{project.name}'.",
        metadata={"deleted_project_id": str(pid)},
    )


def list_mcp_servers(
    db: Session,
    *,
    category: str | None = None,
    verified_status: str | None = None,
    search: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[MCPServer]:
    items = list(db.store.mcp_servers.values())
    if category:
        cat_low = category.strip().lower()
        items = [s for s in items if (s.category or "").lower() == cat_low]
    if verified_status:
        ver_low = verified_status.strip().lower()
        items = [s for s in items if (s.verified_status or "").lower() == ver_low]
    if search and search.strip():
        needle = search.strip().lower()
        items = [
            s
            for s in items
            if needle in (s.name or "").lower()
            or needle in (s.description or "").lower()
            or needle in (s.package_name or "").lower()
            or needle in (s.title or "").lower()
        ]
    items.sort(key=lambda s: (s.category, s.name))
    return items[offset : offset + limit]


def get_mcp_server(db: Session, server_id: uuid.UUID | str) -> MCPServer:
    sid = _normalize_uuid(server_id, "MCP server")
    server = db.store.mcp_servers.get(sid)
    if server is None:
        raise ResourceNotFoundError(f"MCP server '{sid}' was not found.")
    return server


def _sanitize_install_metadata(value: Any) -> Any:
    if isinstance(value, Mapping):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if any(tok in key_str.lower() for tok in ("secret", "password", "token", "api_key", "apikey", "credential")) and not isinstance(v, (bool, list)):
                continue
            cleaned[key_str] = _sanitize_install_metadata(v)
        return cleaned
    if isinstance(value, list):
        return [_sanitize_install_metadata(item) for item in value]
    return value


def _merge_str_lists(existing: Sequence[Any] | None, incoming: Sequence[Any] | None) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for seq in (existing or (), incoming or ()):
        for item in seq:
            if not isinstance(item, str):
                continue
            cleaned = item.strip()
            if not cleaned:
                continue
            key = cleaned.lower()
            if key not in seen:
                seen.add(key)
                result.append(cleaned)
    return result


def _coerce_choice(raw: Any, allowed: tuple[str, ...], default: str) -> str:
    if isinstance(raw, str):
        cand = raw.strip()
        for opt in allowed:
            if opt.lower() == cand.lower():
                return opt
    return default


def _to_decimal_score(value: Any) -> Decimal:
    try:
        num = float(value)
    except (TypeError, ValueError):
        num = 0.0
    return Decimal(str(round(max(0.0, min(100.0, num)), 2)))


def upsert_discovered_mcp_server(db: Session, metadata: Mapping[str, Any]) -> MCPServer:
    reg_id = str(metadata.get("registry_identifier") or "").strip() or None
    pkg = str(metadata.get("package_name") or "").strip()
    name = str(metadata.get("name") or pkg or reg_id or "mcp-server").strip()
    if not pkg:
        pkg = reg_id or name

    existing: MCPServer | None = None
    for srv in db.store.mcp_servers.values():
        if reg_id and srv.registry_identifier == reg_id:
            existing = srv
            break
        if pkg and srv.package_name == pkg:
            existing = srv
            break

    now = _utcnow()
    runtime = _coerce_choice(metadata.get("runtime"), MCP_RUNTIMES, "node")
    transport = _coerce_choice(metadata.get("transport"), MCP_TRANSPORTS, "stdio")
    category = _coerce_choice(metadata.get("category"), MCP_CATEGORIES, "Development")
    verified = _coerce_choice(metadata.get("verified_status"), MCP_VERIFIED_STATUSES, "community")
    install_meta = _sanitize_install_metadata(metadata.get("install_metadata") or {})

    if existing is not None:
        existing.name = name or existing.name
        existing.title = str(metadata.get("title") or existing.title or existing.name)
        existing.description = str(metadata.get("description") or existing.description)
        existing.runtime = runtime
        existing.transport = transport
        existing.category = category
        existing.verified_status = verified
        existing.source_url = str(metadata.get("source_url") or existing.source_url)
        existing.repository_url = str(metadata.get("repository_url") or existing.repository_url)
        existing.documentation_url = str(metadata.get("documentation_url") or existing.documentation_url)
        existing.version = str(metadata.get("version") or existing.version)
        existing.capabilities = _merge_str_lists(existing.capabilities, metadata.get("capabilities"))
        if install_meta:
            existing.install_metadata = install_meta
        existing.last_discovered_at = now
        return existing

    created = MCPServer(
        id=uuid.uuid4(),
        name=name,
        package_name=pkg,
        description=str(metadata.get("description") or ""),
        runtime=runtime,
        transport=transport,
        source_url=str(metadata.get("source_url") or ""),
        category=category,
        capabilities=_merge_str_lists(None, metadata.get("capabilities")),
        verified_status=verified,
        registry_identifier=reg_id,
        title=str(metadata.get("title") or name),
        version=str(metadata.get("version") or ""),
        repository_url=str(metadata.get("repository_url") or ""),
        documentation_url=str(metadata.get("documentation_url") or ""),
        install_metadata=install_meta if isinstance(install_meta, dict) else {},
        registry_source=str(metadata.get("registry_source") or "registry"),
        last_discovered_at=now,
        created_at=now,
    )
    db.store.mcp_servers[created.id] = created
    return created


def replace_project_recommendations(
    db: Session,
    project_id: uuid.UUID | str,
    *,
    analysis_id: uuid.UUID | None,
    items: Sequence[Mapping[str, Any]],
    activity_metadata: dict[str, Any] | None = None,
) -> list[ProjectRecommendation]:
    pid = _normalize_uuid(project_id, "project")
    get_project(db, pid)
    ws = db.workspace
    for key in [k for k, v in ws.recommendations.items() if v.project_id == pid]:
        ws.recommendations.pop(key, None)

    created: list[ProjectRecommendation] = []
    now = _utcnow()
    for item in items:
        sid = _normalize_uuid(item["server_id"], "MCP server")
        server = db.store.mcp_servers.get(sid)
        rec = ProjectRecommendation(
            id=uuid.uuid4(),
            project_id=pid,
            analysis_id=analysis_id,
            server_id=sid,
            rank=int(item["rank"]),
            score=float(_to_decimal_score(item["score"])),
            match_type=str(item.get("match_type") or "partial"),
            matched_capabilities=list(item.get("matched_capabilities") or []),
            missing_capabilities=list(item.get("missing_capabilities") or []),
            score_breakdown=dict(item.get("score_breakdown") or {}),
            explanation=str(item.get("explanation") or ""),
            created_at=now,
            server=server,
        )
        ws.recommendations[rec.id] = rec
        created.append(rec)

    _record_activity(
        db,
        project_id=pid,
        event_type="mcp_recommendations_generated",
        description=f"Generated {len(created)} MCP server recommendations.",
        metadata={"count": len(created), "analysis_id": str(analysis_id) if analysis_id else None},
    )
    return created


def list_project_recommendations(
    db: Session,
    project_id: uuid.UUID | str,
) -> list[ProjectRecommendation]:
    pid = _normalize_uuid(project_id, "project")
    get_project(db, pid)
    items = [r for r in db.workspace.recommendations.values() if r.project_id == pid]
    for rec in items:
        if rec.server is None:
            rec.server = db.store.mcp_servers.get(rec.server_id)
    items.sort(key=lambda r: r.rank)
    return items


def get_or_create_installation(
    db: Session,
    *,
    server_id: uuid.UUID | str,
    device_id: str | None = None,
) -> Installation:
    sid = _normalize_uuid(server_id, "MCP server")
    server = get_mcp_server(db, sid)
    target_device = (device_id or "local-dev").strip() or "local-dev"

    for inst in db.store.installations.values():
        if inst.server_id == sid and inst.device_id == target_device:
            inst.server = server
            return inst

    now = _utcnow()
    inst = Installation(
        id=uuid.uuid4(),
        device_id=target_device,
        server_id=sid,
        installation_status="pending",
        installed_version="",
        connection_status="disconnected",
        created_at=now,
        updated_at=now,
        server=server,
    )
    db.store.installations[inst.id] = inst
    return inst


def list_project_integrations(
    db: Session,
    project_id: uuid.UUID | str,
) -> list[ProjectIntegration]:
    pid = _normalize_uuid(project_id, "project")
    get_project(db, pid)
    items = [pi for pi in db.workspace.project_integrations.values() if pi.project_id == pid]
    for item in items:
        if item.installation is None:
            item.installation = db.store.installations.get(item.installation_id)
        if item.installation is not None and item.installation.server is None:
            item.installation.server = db.store.mcp_servers.get(item.installation.server_id)
    items.sort(key=lambda pi: pi.created_at, reverse=True)
    return items


def upsert_or_update_project_integration(
    db: Session,
    *,
    project_id: uuid.UUID | str,
    server_id: uuid.UUID | str,
    enabled: bool = True,
    permissions: dict[str, Any] | None = None,
    configuration_status: str = "pending",
    device_id: str | None = None,
) -> ProjectIntegration:
    pid = _normalize_uuid(project_id, "project")
    get_project(db, pid)
    inst = get_or_create_installation(db, server_id=server_id, device_id=device_id)
    now = _utcnow()

    for existing in db.workspace.project_integrations.values():
        if existing.project_id == pid and existing.installation_id == inst.id:
            existing.enabled = enabled
            if permissions is not None:
                existing.permissions = dict(permissions)
            existing.configuration_status = configuration_status
            existing.updated_at = now
            existing.installation = inst
            _record_activity(
                db,
                project_id=pid,
                event_type="integration_updated",
                description=f"Updated integration '{inst.server.name if inst.server else server_id}'.",
            )
            return existing

    created = ProjectIntegration(
        id=uuid.uuid4(),
        project_id=pid,
        installation_id=inst.id,
        enabled=enabled,
        configuration_status=configuration_status,
        permissions=dict(permissions or {}),
        created_at=now,
        updated_at=now,
        installation=inst,
    )
    db.workspace.project_integrations[created.id] = created
    _record_activity(
        db,
        project_id=pid,
        event_type="integration_created",
        description=f"Linked integration '{inst.server.name if inst.server else server_id}'.",
    )
    return created


def update_project_integration_by_id(
    db: Session,
    *,
    project_id: uuid.UUID | str,
    integration_id: uuid.UUID | str,
    patch: ProjectIntegrationUpdate | Mapping[str, Any],
) -> ProjectIntegration:
    pid = _normalize_uuid(project_id, "project")
    iid = _normalize_uuid(integration_id, "project integration")
    get_project(db, pid)
    item = db.workspace.project_integrations.get(iid)
    if item is None or item.project_id != pid:
        raise ResourceNotFoundError(f"Project integration '{iid}' was not found.")
    updates = _to_mapping(patch, exclude_unset=True)
    for k, v in updates.items():
        setattr(item, k, v)
    item.updated_at = _utcnow()
    if item.installation is None:
        item.installation = db.store.installations.get(item.installation_id)
    if "enabled" in updates:
        _record_activity(
            db,
            project_id=pid,
            event_type="integration_toggled",
            description="Updated integration enabled status.",
        )
    else:
        _record_activity(
            db,
            project_id=pid,
            event_type="integration_updated",
            description="Updated project integration.",
        )
    return item


def list_jobs(
    db: Session,
    *,
    project_id: uuid.UUID | str | None = None,
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[ExecutionJob]:
    items = list(db.workspace.execution_jobs.values())
    if project_id is not None:
        pid = _normalize_uuid(project_id, "project")
        items = [j for j in items if j.project_id == pid]
    if status is not None:
        items = [j for j in items if j.status == status]
    items.sort(key=lambda j: j.created_at, reverse=True)
    return items[offset : offset + limit]


def get_job(db: Session, job_id: uuid.UUID | str) -> ExecutionJob:
    jid = _normalize_uuid(job_id, "execution job")
    job = db.workspace.execution_jobs.get(jid)
    if job is None:
        raise ResourceNotFoundError(f"Execution job '{jid}' was not found.")
    return job


def list_local_agents(db: Session) -> list[LocalAgent]:
    items = list(db.store.local_agents.values())
    items.sort(key=lambda a: a.updated_at, reverse=True)
    return items


def get_local_agent(db: Session, agent_id: str) -> LocalAgent | None:
    return db.store.local_agents.get(agent_id)


def upsert_local_agent(
    db: Session,
    *,
    agent_id: str,
    name: str = "",
    agent_version: str = "",
    os_info: str = "",
    capabilities: Mapping[str, Any] | None = None,
    status: str = "online",
) -> LocalAgent:
    now = _utcnow()
    existing = db.store.local_agents.get(agent_id)
    if existing is not None:
        if name:
            existing.name = name
        if agent_version:
            existing.agent_version = agent_version
        if os_info:
            existing.os_info = os_info
        if capabilities is not None:
            existing.capabilities = dict(capabilities)
        existing.status = status
        existing.last_heartbeat_at = now
        existing.connected_at = now
        existing.updated_at = now
        return existing

    created = LocalAgent(
        id=agent_id,
        name=name or agent_id,
        status=status,
        agent_version=agent_version,
        os_info=os_info,
        capabilities=dict(capabilities or {}),
        last_heartbeat_at=now,
        connected_at=now,
        created_at=now,
        updated_at=now,
    )
    db.store.local_agents[agent_id] = created
    return created


def update_local_agent_heartbeat(
    db: Session,
    agent_id: str,
    *,
    heartbeat_at: datetime | None = None,
    status: str | None = None,
    capabilities: Mapping[str, Any] | None = None,
) -> LocalAgent | None:
    agent = db.store.local_agents.get(agent_id)
    if agent is None:
        return None
    now = heartbeat_at or _utcnow()
    agent.last_heartbeat_at = now
    agent.updated_at = now
    if status:
        agent.status = status
    if capabilities is not None:
        agent.capabilities = dict(capabilities)
    return agent


def set_local_agent_status(db: Session, agent_id: str, status: str) -> LocalAgent | None:
    agent = db.store.local_agents.get(agent_id)
    if agent is None:
        return None
    agent.status = status
    agent.updated_at = _utcnow()
    return agent


def create_execution_job(
    db: Session,
    *,
    project_id: uuid.UUID,
    setup_plan_id: uuid.UUID | None,
    server_id: uuid.UUID | None,
    agent_id: str | None,
    job_type: str = "installation",
    status: str = "pending",
    approval_status: str = "approved",
    current_step: str = "Queued for Local Agent",
    progress_pct: int = 0,
    logs: list[dict[str, Any]] | None = None,
    result: dict[str, Any] | None = None,
    activity_event_type: str | None = None,
    activity_description: str | None = None,
    activity_metadata: dict[str, Any] | None = None,
) -> ExecutionJob:
    now = _utcnow()
    job = ExecutionJob(
        id=uuid.uuid4(),
        project_id=project_id,
        setup_plan_id=setup_plan_id,
        server_id=server_id,
        agent_id=agent_id,
        job_type=job_type,
        status=status,
        approval_status=approval_status,
        current_step=current_step,
        progress_pct=progress_pct,
        logs=list(logs or []),
        result=dict(result or {}),
        created_at=now,
        updated_at=now,
    )
    db.workspace.execution_jobs[job.id] = job
    if activity_event_type:
        _record_activity(
            db,
            project_id=project_id,
            event_type=activity_event_type,
            description=activity_description or current_step,
            metadata=activity_metadata or {"job_id": str(job.id)},
        )
    return job


def update_execution_job_progress(
    db: Session,
    job_id: uuid.UUID | str,
    *,
    status: str,
    agent_id: str | None = None,
    current_step: str | None = None,
    progress_pct: int | None = None,
    log_entry: dict[str, Any] | None = None,
    error_message: str | None = None,
    result: dict[str, Any] | None = None,
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
    activity_event_type: str | None = None,
    activity_description: str | None = None,
    activity_metadata: dict[str, Any] | None = None,
) -> ExecutionJob:
    jid = _normalize_uuid(job_id, "execution job")
    job = db.workspace.execution_jobs.get(jid)
    if job is None:
        _, job = db.store.find_execution_job_global(jid)
    if job is None:
        raise ResourceNotFoundError(f"Execution job '{jid}' was not found.")
    job.status = status
    if agent_id is not None:
        job.agent_id = agent_id
    if current_step is not None:
        job.current_step = current_step
    if progress_pct is not None:
        job.progress_pct = progress_pct
    if log_entry is not None:
        job.logs = [*job.logs, log_entry][-200:]
    if error_message is not None:
        job.error_message = error_message
    if result is not None:
        job.result = dict(result)
    if started_at is not None and job.started_at is None:
        job.started_at = started_at
    if completed_at is not None:
        job.completed_at = completed_at
    job.updated_at = _utcnow()
    if activity_event_type:
        _record_activity(
            db,
            project_id=job.project_id,
            event_type=activity_event_type,
            description=activity_description or job.current_step,
            metadata=activity_metadata or {"job_id": str(job.id)},
        )
    return job


def mark_installation_and_integration_completed(
    db: Session,
    *,
    project_id: uuid.UUID | None,
    server_id: uuid.UUID | None,
    installed_version: str = "",
    configuration_status: str = "configured",
) -> None:
    if server_id is None:
        return
    inst = get_or_create_installation(db, server_id=server_id)
    inst.installation_status = "installed"
    if installed_version:
        inst.installed_version = installed_version
    inst.updated_at = _utcnow()
    if project_id is not None:
        ws, _ = (db.workspace, None)
        if project_id in ws.projects:
            upsert_or_update_project_integration(
                db,
                project_id=project_id,
                server_id=server_id,
                enabled=True,
                configuration_status=configuration_status,
            )


def create_project_analysis(
    db: Session,
    *,
    project_id: uuid.UUID | str,
    analysis_dict: dict[str, Any],
    provider: str,
    model_name: str,
) -> ProjectAnalysis:
    pid = _normalize_uuid(project_id, "project")
    get_project(db, pid)
    record = ProjectAnalysis(
        id=uuid.uuid4(),
        project_id=pid,
        provider=provider,
        model_name=model_name,
        analysis=dict(analysis_dict),
        created_at=_utcnow(),
    )
    db.workspace.analyses[record.id] = record
    _record_activity(
        db,
        project_id=pid,
        event_type="project_analyzed",
        description=f"Analyzed project requirements using {provider} ({model_name}).",
        metadata={"provider": provider, "model_name": model_name},
    )
    return record


def list_project_analyses(
    db: Session,
    project_id: uuid.UUID | str,
    *,
    limit: int = 20,
    offset: int = 0,
) -> list[ProjectAnalysis]:
    pid = _normalize_uuid(project_id, "project")
    get_project(db, pid)
    items = [a for a in db.workspace.analyses.values() if a.project_id == pid]
    items.sort(key=lambda a: a.created_at, reverse=True)
    return items[offset : offset + limit]


def upsert_setup_plan(
    db: Session,
    *,
    project_id: uuid.UUID | str,
    server_id: uuid.UUID | str,
    analysis_id: uuid.UUID | None,
    status: str,
    setup_complexity: str,
    installation_method: str,
    plan_data: dict[str, Any],
    user_config: dict[str, Any],
    history_entry: dict[str, Any] | None = None,
) -> SetupPlan:
    pid = _normalize_uuid(project_id, "project")
    sid = _normalize_uuid(server_id, "MCP server")
    get_project(db, pid)
    server = get_mcp_server(db, sid)
    now = _utcnow()

    for existing in db.workspace.setup_plans.values():
        if existing.project_id == pid and existing.server_id == sid:
            existing.analysis_id = analysis_id
            existing.status = status
            existing.setup_complexity = setup_complexity
            existing.installation_method = installation_method
            existing.plan_data = dict(plan_data)
            existing.user_config = dict(user_config)
            if history_entry is not None:
                existing.approval_history = [*existing.approval_history, history_entry]
            existing.updated_at = now
            existing.server = server
            return existing

    plan = SetupPlan(
        id=uuid.uuid4(),
        project_id=pid,
        server_id=sid,
        analysis_id=analysis_id,
        status=status,
        setup_complexity=setup_complexity,
        installation_method=installation_method,
        plan_data=dict(plan_data),
        user_config=dict(user_config),
        approval_history=[history_entry] if history_entry is not None else [],
        created_at=now,
        updated_at=now,
        server=server,
    )
    db.workspace.setup_plans[plan.id] = plan
    return plan


def list_setup_plans_for_project(
    db: Session,
    project_id: uuid.UUID | str,
    *,
    status: str | None = None,
) -> list[SetupPlan]:
    pid = _normalize_uuid(project_id, "project")
    get_project(db, pid)
    items = [p for p in db.workspace.setup_plans.values() if p.project_id == pid]
    if status is not None:
        items = [p for p in items if p.status == status]
    for p in items:
        if p.server is None:
            p.server = db.store.mcp_servers.get(p.server_id)
    items.sort(key=lambda p: p.updated_at, reverse=True)
    return items


def get_setup_plan(db: Session, plan_id: uuid.UUID | str) -> SetupPlan:
    pid = _normalize_uuid(plan_id, "setup plan")
    plan = db.workspace.setup_plans.get(pid)
    if plan is None:
        raise ResourceNotFoundError(f"Setup plan '{pid}' was not found.")
    if plan.server is None:
        plan.server = db.store.mcp_servers.get(plan.server_id)
    return plan


def save_setup_plan_edit(
    db: Session,
    plan_id: uuid.UUID | str,
    *,
    status: str,
    plan_data: dict[str, Any],
    user_config: dict[str, Any],
    notes: str = "",
    history_entry: dict[str, Any] | None = None,
) -> SetupPlan:
    plan = get_setup_plan(db, plan_id)
    plan.status = status
    plan.plan_data = dict(plan_data)
    plan.user_config = dict(user_config)
    if notes:
        plan.approval_notes = notes
    if history_entry is not None:
        plan.approval_history = [*plan.approval_history, history_entry]
    plan.updated_at = _utcnow()
    return plan


def record_setup_plan_decision(
    db: Session,
    plan_id: uuid.UUID | str,
    *,
    status: str,
    notes: str = "",
    history_entry: dict[str, Any] | None = None,
) -> SetupPlan:
    plan = get_setup_plan(db, plan_id)
    now = _utcnow()
    plan.status = status
    plan.approval_notes = notes
    if status == "approved":
        plan.approved_at = now
    elif status == "rejected":
        plan.rejected_at = now
    if history_entry is not None:
        plan.approval_history = [*plan.approval_history, history_entry]
    plan.updated_at = now
    return plan


def list_activity_logs(
    db: Session,
    *,
    project_id: uuid.UUID | str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ActivityLog]:
    items = list(db.workspace.activity_logs.values())
    if project_id is not None:
        pid = _normalize_uuid(project_id, "project")
        items = [a for a in items if a.project_id == pid]
    items.sort(key=lambda a: a.created_at, reverse=True)
    return items[offset : offset + limit]


def get_latest_setup_plan_for_server(
    db: Session,
    *,
    server_id: uuid.UUID | str,
    project_id: uuid.UUID | str | None = None,
) -> SetupPlan | None:
    sid = _normalize_uuid(server_id, "MCP server")
    items = [p for p in db.workspace.setup_plans.values() if p.server_id == sid]
    if project_id is not None:
        pid = _normalize_uuid(project_id, "project")
        items = [p for p in items if p.project_id == pid]
    if not items:
        return None
    items.sort(key=lambda p: p.updated_at, reverse=True)
    return items[0]


def list_health_checks_for_installation(
    db: Session,
    installation_id: uuid.UUID | str,
    *,
    limit: int = 20,
) -> list[MCPHealthCheck]:
    iid = _normalize_uuid(installation_id, "installation")
    items = [h for h in db.store.mcp_health_checks.values() if h.installation_id == iid]
    items.sort(key=lambda h: h.checked_at, reverse=True)
    return items[:limit]


def record_health_check_result(
    db: Session,
    *,
    installation: Installation,
    agent_id: str | None,
    connection_status: str,
    transport: str = "",
    latency_ms: int | None = None,
    initialized_ok: bool = False,
    error_message: str = "",
    checked_at: datetime | None = None,
) -> MCPHealthCheck:
    ts = checked_at or _utcnow()
    check = MCPHealthCheck(
        id=uuid.uuid4(),
        installation_id=installation.id,
        agent_id=agent_id,
        connection_status=connection_status,
        transport=transport,
        latency_ms=latency_ms,
        initialized_ok=initialized_ok,
        error_message=error_message,
        checked_at=ts,
    )
    db.store.mcp_health_checks[check.id] = check
    installation.connection_status = connection_status
    installation.health_message = error_message or ("Connected" if initialized_ok else connection_status)
    installation.last_health_check_at = ts
    if connection_status == "connected" and initialized_ok:
        installation.last_healthy_at = ts
    installation.updated_at = ts
    return check


def update_installation_credential_requirements(
    db: Session,
    installation: Installation,
    requirements: list[dict[str, Any]],
) -> Installation:
    _ = db
    installation.credential_requirements = list(requirements)
    installation.updated_at = _utcnow()
    return installation


def list_server_tools(
    db: Session,
    server_id: uuid.UUID | str,
) -> list[MCPTool]:
    sid = _normalize_uuid(server_id, "MCP server")
    items = [t for t in db.store.mcp_tools.values() if t.server_id == sid]
    items.sort(key=lambda t: t.tool_name)
    return items


def mark_server_tools_stale(
    db: Session,
    server_id: uuid.UUID | str,
    *,
    status: str = "stale",
) -> list[MCPTool]:
    sid = _normalize_uuid(server_id, "MCP server")
    now = _utcnow()
    updated: list[MCPTool] = []
    for tool in db.store.mcp_tools.values():
        if tool.server_id == sid:
            tool.discovery_status = status
            tool.updated_at = now
            updated.append(tool)
    return updated


def replace_server_tools(
    db: Session,
    *,
    server_id: uuid.UUID | str,
    installation: Installation | None,
    tools_payload: Sequence[Mapping[str, Any]],
    synced_at: datetime | None = None,
) -> list[MCPTool]:
    sid = _normalize_uuid(server_id, "MCP server")
    ts = synced_at or _utcnow()
    for key in [k for k, v in db.store.mcp_tools.items() if v.server_id == sid]:
        db.store.mcp_tools.pop(key, None)

    created: list[MCPTool] = []
    for item in tools_payload:
        tool = MCPTool(
            id=uuid.uuid4(),
            server_id=sid,
            installation_id=installation.id if installation is not None else None,
            tool_name=str(item["name"]),
            description=str(item.get("description") or ""),
            input_schema=dict(item.get("input_schema") or {}),
            discovery_status="discovered",
            discovered_at=ts,
            updated_at=ts,
        )
        db.store.mcp_tools[tool.id] = tool
        created.append(tool)

    if installation is not None:
        installation.tools_last_synced_at = ts
        installation.updated_at = ts
    return created


def record_project_activity(
    db: Session,
    *,
    project_id: uuid.UUID | str | None,
    event_type: str,
    description: str,
    metadata: dict[str, Any] | None = None,
) -> ActivityLog:
    pid = _normalize_uuid(project_id, "project") if project_id is not None else None
    return _record_activity(
        db,
        project_id=pid,
        event_type=event_type,
        description=description,
        metadata=metadata,
    )


def list_discovered_tools_for_project(
    db: Session,
    project_id: uuid.UUID | str,
) -> list[Any]:
    from app.orchestration.schemas import DiscoveredToolContext

    pid = _normalize_uuid(project_id, "project")
    integrations = list_project_integrations(db, pid)
    contexts: list[DiscoveredToolContext] = []
    seen: set[tuple[str, str]] = set()

    for integration in integrations:
        inst = integration.installation
        if inst is None:
            continue
        server = inst.server or db.store.mcp_servers.get(inst.server_id)
        if server is None:
            continue
        for tool in list_server_tools(db, server.id):
            if tool.discovery_status != "discovered":
                continue
            key = (str(server.id), tool.tool_name)
            if key in seen:
                continue
            seen.add(key)
            contexts.append(
                DiscoveredToolContext(
                    server_id=str(server.id),
                    server_name=server.name,
                    connection_status=inst.connection_status,
                    enabled=bool(integration.enabled),
                    tool_name=tool.tool_name,
                    description=tool.description or "",
                    input_schema=dict(tool.input_schema or {}),
                    permissions=dict(integration.permissions or {}),
                )
            )
    return contexts


def get_mcp_tool_schema(
    db: Session,
    server_id: uuid.UUID | str | None,
    tool_name: str,
) -> dict[str, Any]:
    if server_id is None:
        return {}
    sid = _normalize_uuid(server_id, "MCP server")
    for tool in db.store.mcp_tools.values():
        if tool.server_id == sid and tool.tool_name == tool_name:
            return dict(tool.input_schema or {})
    return {}


def create_agent_task_run(
    db: Session,
    *,
    project_id: uuid.UUID | str,
    user_task: str,
    provider: str,
    model_name: str,
    status: str,
    approval_status: str,
    plan_summary: str,
    execution_plan: dict[str, Any],
    steps_payload: Sequence[Mapping[str, Any]],
) -> AgentTaskRun:
    pid = _normalize_uuid(project_id, "project")
    get_project(db, pid)
    now = _utcnow()
    run = AgentTaskRun(
        id=uuid.uuid4(),
        project_id=pid,
        user_task=user_task,
        provider=provider,
        model_name=model_name,
        status=status,
        approval_status=approval_status,
        plan_summary=plan_summary,
        execution_plan=dict(execution_plan),
        created_at=now,
        updated_at=now,
    )
    for item in steps_payload:
        sid = _normalize_uuid(item["server_id"], "MCP server") if item.get("server_id") else None
        step = AgentTaskStep(
            id=uuid.uuid4(),
            run_id=run.id,
            step_index=int(item["step_index"]),
            title=str(item["title"]),
            step_type=str(item.get("step_type") or "mcp_tool"),
            server_id=sid,
            tool_name=str(item.get("tool_name") or ""),
            operation_category=str(item.get("operation_category") or "uncertain"),
            requires_approval=bool(item.get("requires_approval", True)),
            approval_status=str(item.get("approval_status") or "not_required"),
            depends_on=list(item.get("depends_on") or []),
            arguments=dict(item.get("arguments") or {}),
            selection_reason=str(item.get("selection_reason") or ""),
            expected_effect=str(item.get("expected_effect") or ""),
            status=str(item.get("status") or "pending"),
            created_at=now,
            updated_at=now,
            server=db.store.mcp_servers.get(sid) if sid else None,
        )
        run.steps.append(step)
        db.workspace.agent_task_steps[step.id] = step

    db.workspace.agent_task_runs[run.id] = run
    return run


def get_agent_task_run(db: Session, run_id: uuid.UUID | str) -> AgentTaskRun:
    rid = _normalize_uuid(run_id, "agent task run")
    run = db.workspace.agent_task_runs.get(rid)
    if run is None:
        raise ResourceNotFoundError(f"Agent task run '{rid}' was not found.")
    return run


def list_agent_task_runs(
    db: Session,
    project_id: uuid.UUID | str,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[AgentTaskRun]:
    pid = _normalize_uuid(project_id, "project")
    get_project(db, pid)
    items = [r for r in db.workspace.agent_task_runs.values() if r.project_id == pid]
    items.sort(key=lambda r: r.created_at, reverse=True)
    return items[offset : offset + limit]


def update_agent_task_run(
    db: Session,
    run_id: uuid.UUID | str,
    *,
    status: str | None = None,
    approval_status: str | None = None,
    approved_snapshot_hash: str | None = None,
    final_summary: str | None = None,
    error_message: str | None = None,
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
) -> AgentTaskRun:
    run = get_agent_task_run(db, run_id)
    if status is not None:
        run.status = status
    if approval_status is not None:
        run.approval_status = approval_status
    if approved_snapshot_hash is not None:
        run.approved_snapshot_hash = approved_snapshot_hash
    if final_summary is not None:
        run.final_summary = final_summary
    if error_message is not None:
        run.error_message = error_message
    if started_at is not None and run.started_at is None:
        run.started_at = started_at
    if completed_at is not None:
        run.completed_at = completed_at
    run.updated_at = _utcnow()
    return run


def update_agent_task_step(
    db: Session,
    step_id: uuid.UUID | str,
    *,
    status: str | None = None,
    approval_status: str | None = None,
    output_data: dict[str, Any] | None = None,
    raw_text_output: str | None = None,
    error_message: str | None = None,
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
) -> AgentTaskStep:
    sid = _normalize_uuid(step_id, "agent task step")
    step = db.workspace.agent_task_steps.get(sid)
    if step is None:
        raise ResourceNotFoundError(f"Agent task step '{sid}' was not found.")
    if status is not None:
        step.status = status
    if approval_status is not None:
        step.approval_status = approval_status
    if output_data is not None:
        step.output_data = dict(output_data)
    if raw_text_output is not None:
        step.raw_text_output = raw_text_output
    if error_message is not None:
        step.error_message = error_message
    if started_at is not None and step.started_at is None:
        step.started_at = started_at
    if completed_at is not None:
        step.completed_at = completed_at
    step.updated_at = _utcnow()
    return step
