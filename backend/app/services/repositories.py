"""Database repository layer keeping all SQLAlchemy queries outside route handlers."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.exc import IntegrityError, InterfaceError, OperationalError
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.errors import (
    BadRequestError,
    ConflictError,
    DatabaseConnectionError,
    ResourceNotFoundError,
)
from app.models.entities import (
    AGENT_TASK_RUN_STATUSES,
    AGENT_TASK_STEP_STATUSES,
    AGENT_TASK_STEP_TYPES,
    APPROVAL_STATUSES,
    CONNECTION_STATUSES,
    JOB_STATUSES,
    LOCAL_AGENT_STATUSES,
    MCP_CATEGORIES,
    MCP_MATCH_TYPES,
    MCP_RUNTIMES,
    MCP_TRANSPORTS,
    MCP_VERIFIED_STATUSES,
    OPERATION_CATEGORIES,
    SETUP_PLAN_STATUSES,
    TOOL_DISCOVERY_STATUSES,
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

if TYPE_CHECKING:
    from app.orchestration.schemas import DiscoveredToolContext

logger = logging.getLogger(__name__)

_PROJECT_CREATE_FIELDS = frozenset(
    {
        "name",
        "description",
        "project_type",
        "status",
        "natural_language_prompt",
        "development_goal",
    }
)
_PROJECT_UPDATE_FIELDS = _PROJECT_CREATE_FIELDS
_INTEGRATION_UPDATE_FIELDS = frozenset({"enabled", "permissions", "configuration_status"})


@contextmanager
def _translate_db_errors(db: Session, action: str) -> Generator[None, None, None]:
    """Translate SQLAlchemy driver/constraint errors into safe domain exceptions."""
    try:
        yield
    except (OperationalError, InterfaceError) as exc:
        db.rollback()
        logger.error("Database connection error during %s (%s).", action, type(exc).__name__)
        raise DatabaseConnectionError() from None
    except IntegrityError as exc:
        db.rollback()
        logger.warning("Database integrity error during %s (%s).", action, type(exc).__name__)
        raise ConflictError("Operation violates a database constraint.") from None


def _to_mapping(payload: Mapping[str, Any] | Any, *, exclude_unset: bool = False) -> dict[str, Any]:
    if hasattr(payload, "model_dump"):
        return dict(payload.model_dump(exclude_unset=exclude_unset))
    if isinstance(payload, Mapping):
        return dict(payload)
    raise BadRequestError("Payload must be a mapping or schema object.")


def _record_activity(
    db: Session,
    *,
    project_id: uuid.UUID | None,
    event_type: str,
    description: str,
    metadata: dict[str, Any] | None = None,
) -> ActivityLog:
    entry = ActivityLog(
        project_id=project_id,
        event_type=event_type,
        description=description,
        metadata_=metadata or {},
    )
    db.add(entry)
    return entry


def _normalize_uuid(value: uuid.UUID | str, label: str) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise BadRequestError(f"Invalid {label} identifier.") from exc


def _load_project_integration_with_relations(
    db: Session,
    integration_id: uuid.UUID,
) -> ProjectIntegration:
    stmt = (
        select(ProjectIntegration)
        .options(joinedload(ProjectIntegration.installation).joinedload(Installation.server))
        .where(ProjectIntegration.id == integration_id)
    )
    integration = db.execute(stmt).scalar_one_or_none()
    if integration is None:
        raise ResourceNotFoundError("Project integration not found.")
    return integration


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------


def list_projects(
    db: Session,
    *,
    user_id: uuid.UUID | None = None,
    status: str | None = None,
    project_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Project]:
    stmt = select(Project)
    if user_id is not None:
        stmt = stmt.where(Project.user_id == user_id)
    if status is not None:
        stmt = stmt.where(Project.status == status)
    if project_type is not None:
        stmt = stmt.where(Project.project_type == project_type)
    stmt = stmt.order_by(Project.updated_at.desc(), Project.created_at.desc())
    stmt = stmt.limit(limit).offset(offset)

    with _translate_db_errors(db, "list_projects"):
        return list(db.execute(stmt).scalars().all())


def get_project(
    db: Session,
    project_id: uuid.UUID | str,
    *,
    user_id: uuid.UUID | None = None,
) -> Project:
    pid = _normalize_uuid(project_id, "project")
    stmt = select(Project).where(Project.id == pid)
    if user_id is not None:
        stmt = stmt.where(Project.user_id == user_id)
    with _translate_db_errors(db, "get_project"):
        project = db.execute(stmt).scalar_one_or_none()
    if project is None:
        raise ResourceNotFoundError("Project not found.")
    return project


def assert_project_owner(
    db: Session,
    project_id: uuid.UUID | str | None,
    user_id: uuid.UUID,
) -> Project:
    if project_id is None:
        raise ResourceNotFoundError("Project not found.")
    return get_project(db, project_id, user_id=user_id)


def create_project(
    db: Session,
    data: Mapping[str, Any] | Any,
    *,
    user_id: uuid.UUID | None = None,
) -> Project:
    raw = _to_mapping(data, exclude_unset=True)
    fields = {k: v for k, v in raw.items() if k in _PROJECT_CREATE_FIELDS}
    name = str(fields.get("name", "")).strip()
    if not name or len(name) > 160:
        raise BadRequestError("Project name must be between 1 and 160 characters.")
    fields["name"] = name
    if user_id is not None:
        fields["user_id"] = user_id

    project = Project(**fields)
    with _translate_db_errors(db, "create_project"):
        db.add(project)
        db.flush()
        _record_activity(
            db,
            project_id=project.id,
            event_type="project_created",
            description=f"Created project '{project.name}'.",
            metadata={"project_type": project.project_type, "status": project.status},
        )
        db.commit()
        db.refresh(project)
    return project


def update_project(
    db: Session,
    project_id: uuid.UUID | str,
    patch: Mapping[str, Any] | Any,
    *,
    user_id: uuid.UUID | None = None,
) -> Project:
    project = get_project(db, project_id, user_id=user_id)
    raw = _to_mapping(patch, exclude_unset=True)
    updates = {k: v for k, v in raw.items() if k in _PROJECT_UPDATE_FIELDS}

    if "name" in updates:
        if updates["name"] is None:
            raise BadRequestError("Project name cannot be null.")
        cleaned_name = str(updates["name"]).strip()
        if not cleaned_name or len(cleaned_name) > 160:
            raise BadRequestError("Project name must be between 1 and 160 characters.")
        updates["name"] = cleaned_name

    changed_fields: list[str] = []
    for key, value in updates.items():
        if value is not None and getattr(project, key) != value:
            setattr(project, key, value)
            changed_fields.append(key)

    with _translate_db_errors(db, "update_project"):
        if changed_fields:
            db.add(project)
            _record_activity(
                db,
                project_id=project.id,
                event_type="project_updated",
                description=f"Updated project '{project.name}'.",
                metadata={"changed_fields": sorted(changed_fields)},
            )
            db.commit()
            db.refresh(project)
    return project


def delete_project(
    db: Session,
    project_id: uuid.UUID | str,
    *,
    user_id: uuid.UUID | None = None,
) -> None:
    project = get_project(db, project_id, user_id=user_id)
    deleted_id = project.id
    deleted_name = project.name

    with _translate_db_errors(db, "delete_project"):
        # Write the audit entry with project_id=None so it is preserved identically on
        # both PostgreSQL and SQLite regardless of cascade timing.
        _record_activity(
            db,
            project_id=None,
            event_type="project_deleted",
            description=f"Deleted project '{deleted_name}'.",
            metadata={
                "deleted_project_id": str(deleted_id),
                "project_name": deleted_name,
                **({"user_id": str(project.user_id)} if project.user_id else {}),
            },
        )
        db.delete(project)
        db.commit()


# ---------------------------------------------------------------------------
# MCP Servers
# ---------------------------------------------------------------------------


def list_mcp_servers(
    db: Session,
    *,
    category: str | None = None,
    verified_status: str | None = None,
    search: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[MCPServer]:
    stmt = select(MCPServer)
    if category is not None:
        stmt = stmt.where(MCPServer.category == category)
    if verified_status is not None:
        stmt = stmt.where(MCPServer.verified_status == verified_status)
    if search:
        pattern = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(MCPServer.name).like(pattern),
                func.lower(MCPServer.description).like(pattern),
                func.lower(MCPServer.package_name).like(pattern),
            )
        )
    stmt = stmt.order_by(MCPServer.name.asc())
    stmt = stmt.limit(limit).offset(offset)

    with _translate_db_errors(db, "list_mcp_servers"):
        return list(db.execute(stmt).scalars().all())


def get_mcp_server(db: Session, server_id: uuid.UUID | str) -> MCPServer:
    sid = _normalize_uuid(server_id, "server")
    stmt = select(MCPServer).where(MCPServer.id == sid)
    with _translate_db_errors(db, "get_mcp_server"):
        server = db.execute(stmt).scalar_one_or_none()
    if server is None:
        raise ResourceNotFoundError("MCP server not found.")
    return server


_SECRET_KEY_MARKERS = (
    "secret",
    "token",
    "password",
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "private_key",
)


def _sanitize_install_metadata(value: Any) -> Any:
    """Recursively remove any secret-like keys from install metadata JSON."""
    if isinstance(value, Mapping):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            key_str = str(key)
            lowered = key_str.lower()
            if any(marker in lowered for marker in _SECRET_KEY_MARKERS):
                continue
            cleaned[key_str] = _sanitize_install_metadata(item)
        return cleaned
    if isinstance(value, list):
        return [_sanitize_install_metadata(item) for item in value]
    return value


def _merge_str_lists(existing: Sequence[Any] | None, incoming: Sequence[Any] | None) -> list[str]:
    """Merge string lists preserving order and case-insensitive uniqueness."""
    merged: list[str] = []
    seen: set[str] = set()
    for source in (existing or [], incoming or []):
        for item in source:
            if not isinstance(item, str):
                continue
            text = item.strip()
            if not text:
                continue
            key = text.casefold()
            if key not in seen:
                seen.add(key)
                merged.append(text)
    return merged


def _coerce_choice(raw: Any, allowed: tuple[str, ...], default: str) -> str:
    candidate = str(raw).strip() if raw is not None else ""
    if candidate in allowed:
        return candidate
    return default


def _to_decimal_score(value: Any) -> Decimal:
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise BadRequestError("Recommendation score must be numeric.") from exc
    clamped = min(100.0, max(0.0, numeric))
    return Decimal(f"{clamped:.2f}")


def upsert_discovered_mcp_server(
    db: Session,
    discovered: Mapping[str, Any] | Any,
) -> MCPServer:
    """Insert or update a normalized discovered MCP server safely.

    Matches existing records by ``registry_identifier`` first and then by
    ``package_name``. Never clobbers richer non-empty local fields with empty
    strings, never downgrades curated ``verified`` records to ``community`` or
    ``unverified``, and strips secret-like keys from ``install_metadata``.
    """
    raw = _to_mapping(discovered)

    reg_id_raw = raw.get("registry_identifier")
    registry_identifier = (
        str(reg_id_raw).strip() if isinstance(reg_id_raw, str) and reg_id_raw.strip() else None
    )
    package_name = str(raw.get("package_name") or registry_identifier or "").strip()
    if not package_name:
        raise BadRequestError("Discovered MCP server must include a package_name.")

    name = str(raw.get("name") or package_name).strip()
    title = str(raw.get("title") or name).strip()
    description = str(raw.get("description") or "").strip()
    version = str(raw.get("version") or "").strip()
    repository_url = str(raw.get("repository_url") or "").strip()
    documentation_url = str(raw.get("documentation_url") or "").strip()
    source_url = str(raw.get("source_url") or repository_url or documentation_url).strip()

    runtime = _coerce_choice(raw.get("runtime"), MCP_RUNTIMES, "binary")
    transport = _coerce_choice(raw.get("transport"), MCP_TRANSPORTS, "stdio")
    category = _coerce_choice(raw.get("category"), MCP_CATEGORIES, "Development")
    incoming_verified = _coerce_choice(raw.get("verified_status"), MCP_VERIFIED_STATUSES, "unverified")

    raw_caps = raw.get("capabilities")
    incoming_caps = _merge_str_lists([], raw_caps if isinstance(raw_caps, Sequence) and not isinstance(raw_caps, (str, bytes)) else [])

    raw_install_meta = raw.get("install_metadata")
    install_metadata = (
        _sanitize_install_metadata(raw_install_meta)
        if isinstance(raw_install_meta, Mapping)
        else {}
    )

    registry_source = str(raw.get("registry_source") or "official_mcp_registry").strip()
    if not registry_source:
        registry_source = "official_mcp_registry"

    now = datetime.now(UTC)

    with _translate_db_errors(db, "upsert_discovered_mcp_server"):
        existing: MCPServer | None = None
        if registry_identifier is not None:
            existing = db.execute(
                select(MCPServer).where(MCPServer.registry_identifier == registry_identifier)
            ).scalar_one_or_none()
        if existing is None:
            existing = db.execute(
                select(MCPServer).where(MCPServer.package_name == package_name)
            ).scalar_one_or_none()

        if existing is None:
            server = MCPServer(
                name=name,
                title=title,
                description=description,
                package_name=package_name,
                runtime=runtime,
                transport=transport,
                source_url=source_url,
                repository_url=repository_url,
                documentation_url=documentation_url,
                version=version,
                category=category,
                capabilities=incoming_caps,
                install_metadata=install_metadata,
                registry_identifier=registry_identifier,
                registry_source=registry_source,
                verified_status=incoming_verified,
                last_discovered_at=now,
            )
            db.add(server)
            db.commit()
            db.refresh(server)
            return server

        # Only populate registry_identifier when not already set on this row.
        if registry_identifier is not None and not (existing.registry_identifier or "").strip():
            existing.registry_identifier = registry_identifier

        # Do not overwrite curated/verified display names or clobber non-empty fields.
        is_mutable_metadata = (
            existing.registry_source != "catalog_seed" and existing.verified_status != "verified"
        )
        if not (existing.name or "").strip() or (is_mutable_metadata and name):
            existing.name = name

        if title and (not (existing.title or "").strip() or is_mutable_metadata):
            existing.title = title

        if description and (not (existing.description or "").strip() or is_mutable_metadata):
            existing.description = description

        if version:
            existing.version = version
        if repository_url:
            existing.repository_url = repository_url
        if documentation_url:
            existing.documentation_url = documentation_url
        if source_url:
            existing.source_url = source_url

        if not (existing.runtime or "").strip():
            existing.runtime = runtime
        if not (existing.transport or "").strip():
            existing.transport = transport

        if incoming_caps:
            existing.capabilities = _merge_str_lists(existing.capabilities, incoming_caps)

        if install_metadata:
            existing.install_metadata = install_metadata

        # Preserve curated 'verified' status rather than downgrading to 'community'/'unverified'.
        if existing.verified_status == "verified" and incoming_verified != "verified":
            pass
        else:
            existing.verified_status = incoming_verified

        if registry_source and (
            not (existing.registry_source or "").strip()
            or existing.registry_source == "catalog_seed"
            or registry_source != "catalog_seed"
        ):
            existing.registry_source = registry_source

        existing.last_discovered_at = now
        db.add(existing)
        db.commit()
        db.refresh(existing)
        return existing


# ---------------------------------------------------------------------------
# Project Recommendations
# ---------------------------------------------------------------------------


def replace_project_recommendations(
    db: Session,
    project_id: uuid.UUID | str,
    analysis_id: uuid.UUID | str | None,
    items: Sequence[Mapping[str, Any]],
    *,
    activity_metadata: Mapping[str, Any] | None = None,
) -> list[ProjectRecommendation]:
    """Atomically replace all recommendations for a project and log completion."""
    project = get_project(db, project_id)
    resolved_analysis_id = (
        _normalize_uuid(analysis_id, "analysis") if analysis_id is not None else None
    )

    with _translate_db_errors(db, "replace_project_recommendations"):
        db.execute(
            delete(ProjectRecommendation).where(ProjectRecommendation.project_id == project.id)
        )
        db.flush()

        for index, item in enumerate(items, start=1):
            server_id = _normalize_uuid(item["server_id"], "server")
            rank = int(item.get("rank", index))
            if rank < 1:
                raise BadRequestError("Recommendation rank must be at least 1.")
            match_type = _coerce_choice(item.get("match_type"), MCP_MATCH_TYPES, "partial")
            matched_caps = list(item.get("matched_capabilities") or [])
            missing_caps = list(item.get("missing_capabilities") or [])
            breakdown = dict(item.get("score_breakdown") or {})
            explanation = str(item.get("explanation") or "")

            db.add(
                ProjectRecommendation(
                    project_id=project.id,
                    analysis_id=resolved_analysis_id,
                    server_id=server_id,
                    score=_to_decimal_score(item.get("score", 0.0)),
                    rank=rank,
                    match_type=match_type,
                    matched_capabilities=matched_caps,
                    missing_capabilities=missing_caps,
                    score_breakdown=breakdown,
                    explanation=explanation,
                )
            )
        db.flush()

        log_meta: dict[str, Any] = {
            "analysis_id": str(resolved_analysis_id) if resolved_analysis_id is not None else None,
            "recommendation_count": len(items),
        }
        if activity_metadata:
            for key, value in activity_metadata.items():
                key_str = str(key)
                if any(marker in key_str.lower() for marker in _SECRET_KEY_MARKERS):
                    continue
                log_meta[key_str] = value

        _record_activity(
            db,
            project_id=project.id,
            event_type="mcp_discovery_completed",
            description=(
                f"Completed MCP discovery for project '{project.name}' "
                f"with {len(items)} recommendation(s)."
            ),
            metadata=log_meta,
        )
        db.commit()

        stmt = (
            select(ProjectRecommendation)
            .options(joinedload(ProjectRecommendation.server))
            .where(ProjectRecommendation.project_id == project.id)
            .order_by(ProjectRecommendation.rank.asc())
        )
        return list(db.execute(stmt).scalars().unique().all())


def list_project_recommendations(
    db: Session,
    project_id: uuid.UUID | str,
) -> list[ProjectRecommendation]:
    """Return persisted recommendations for a project ordered by rank ascending."""
    project = get_project(db, project_id)
    stmt = (
        select(ProjectRecommendation)
        .options(joinedload(ProjectRecommendation.server))
        .where(ProjectRecommendation.project_id == project.id)
        .order_by(ProjectRecommendation.rank.asc())
    )
    with _translate_db_errors(db, "list_project_recommendations"):
        return list(db.execute(stmt).scalars().unique().all())


# ---------------------------------------------------------------------------
# Installations (shared device-level records)
# ---------------------------------------------------------------------------


def get_or_create_installation(
    db: Session,
    server_id: uuid.UUID | str,
    device_id: str | None = None,
) -> Installation:
    server = get_mcp_server(db, server_id)
    resolved_device_id = (device_id or settings.default_device_id).strip()
    if not resolved_device_id:
        raise BadRequestError("device_id must not be empty.")

    stmt = select(Installation).where(
        Installation.device_id == resolved_device_id,
        Installation.server_id == server.id,
    )
    with _translate_db_errors(db, "get_installation"):
        existing = db.execute(stmt).scalar_one_or_none()
    if existing is not None:
        return existing

    installation = Installation(
        device_id=resolved_device_id,
        server_id=server.id,
        installation_status="pending",
    )
    try:
        db.add(installation)
        db.flush()
        return installation
    except (OperationalError, InterfaceError) as exc:
        db.rollback()
        logger.error("Database connection error during create_installation (%s).", type(exc).__name__)
        raise DatabaseConnectionError() from None
    except IntegrityError:
        db.rollback()
        # Handle concurrent insert on the (device_id, server_id) unique constraint.
        with _translate_db_errors(db, "refetch_installation"):
            refetched = db.execute(stmt).scalar_one_or_none()
        if refetched is not None:
            return refetched
        raise ConflictError("Could not create installation record.") from None


# ---------------------------------------------------------------------------
# Project Integrations
# ---------------------------------------------------------------------------


def list_project_integrations(
    db: Session,
    project_id: uuid.UUID | str,
) -> list[ProjectIntegration]:
    project = get_project(db, project_id)
    stmt = (
        select(ProjectIntegration)
        .options(joinedload(ProjectIntegration.installation).joinedload(Installation.server))
        .where(ProjectIntegration.project_id == project.id)
        .order_by(ProjectIntegration.created_at.asc())
    )
    with _translate_db_errors(db, "list_project_integrations"):
        return list(db.execute(stmt).scalars().unique().all())


def upsert_or_update_project_integration(
    db: Session,
    project_id: uuid.UUID | str,
    server_id: uuid.UUID | str,
    enabled: bool = True,
    permissions: dict[str, Any] | None = None,
    configuration_status: str | None = None,
    device_id: str | None = None,
) -> ProjectIntegration:
    project = get_project(db, project_id)
    server = get_mcp_server(db, server_id)
    installation = get_or_create_installation(db, server.id, device_id=device_id)

    stmt = select(ProjectIntegration).where(
        ProjectIntegration.project_id == project.id,
        ProjectIntegration.installation_id == installation.id,
    )
    with _translate_db_errors(db, "lookup_project_integration"):
        existing = db.execute(stmt).scalar_one_or_none()

    with _translate_db_errors(db, "upsert_project_integration"):
        if existing is None:
            integration = ProjectIntegration(
                project_id=project.id,
                installation_id=installation.id,
                enabled=bool(enabled),
                permissions=dict(permissions) if permissions is not None else {},
                configuration_status=configuration_status or "pending",
            )
            db.add(integration)
            db.flush()
            _record_activity(
                db,
                project_id=project.id,
                event_type="integration_created",
                description=f"Added integration '{server.name}' to project '{project.name}'.",
                metadata={
                    "integration_id": str(integration.id),
                    "server_id": str(server.id),
                    "server_name": server.name,
                    "enabled": integration.enabled,
                },
            )
            db.commit()
            return _load_project_integration_with_relations(db, integration.id)

        previous_enabled = existing.enabled
        changed_fields: list[str] = []

        if existing.enabled != bool(enabled):
            existing.enabled = bool(enabled)
            changed_fields.append("enabled")
        if permissions is not None and existing.permissions != permissions:
            existing.permissions = dict(permissions)
            changed_fields.append("permissions")
        if (
            configuration_status is not None
            and existing.configuration_status != configuration_status
        ):
            existing.configuration_status = configuration_status
            changed_fields.append("configuration_status")

        if changed_fields:
            db.add(existing)
            event_type = (
                "integration_toggled"
                if previous_enabled != existing.enabled and len(changed_fields) == 1
                else "integration_updated"
            )
            _record_activity(
                db,
                project_id=project.id,
                event_type=event_type,
                description=f"Updated integration '{server.name}' in project '{project.name}'.",
                metadata={
                    "integration_id": str(existing.id),
                    "server_id": str(server.id),
                    "server_name": server.name,
                    "enabled": existing.enabled,
                    "changed_fields": sorted(changed_fields),
                },
            )
            db.commit()
        return _load_project_integration_with_relations(db, existing.id)


def update_project_integration_by_id(
    db: Session,
    project_id: uuid.UUID | str,
    integration_id: uuid.UUID | str,
    patch: Mapping[str, Any] | Any,
) -> ProjectIntegration:
    project = get_project(db, project_id)
    iid = _normalize_uuid(integration_id, "integration")

    stmt = (
        select(ProjectIntegration)
        .options(joinedload(ProjectIntegration.installation).joinedload(Installation.server))
        .where(
            ProjectIntegration.id == iid,
            ProjectIntegration.project_id == project.id,
        )
    )
    with _translate_db_errors(db, "get_project_integration"):
        integration = db.execute(stmt).scalar_one_or_none()
    if integration is None:
        raise ResourceNotFoundError("Project integration not found.")

    raw = _to_mapping(patch, exclude_unset=True)
    updates = {k: v for k, v in raw.items() if k in _INTEGRATION_UPDATE_FIELDS}

    previous_enabled = integration.enabled
    changed_fields: list[str] = []

    if "enabled" in updates and updates["enabled"] is not None:
        new_enabled = bool(updates["enabled"])
        if integration.enabled != new_enabled:
            integration.enabled = new_enabled
            changed_fields.append("enabled")

    if "permissions" in updates and updates["permissions"] is not None:
        new_permissions = dict(updates["permissions"])
        if integration.permissions != new_permissions:
            integration.permissions = new_permissions
            changed_fields.append("permissions")

    if "configuration_status" in updates and updates["configuration_status"] is not None:
        new_status = str(updates["configuration_status"])
        if integration.configuration_status != new_status:
            integration.configuration_status = new_status
            changed_fields.append("configuration_status")

    with _translate_db_errors(db, "update_project_integration"):
        if changed_fields:
            db.add(integration)
            server = integration.installation.server
            event_type = (
                "integration_toggled"
                if previous_enabled != integration.enabled and changed_fields == ["enabled"]
                else "integration_updated"
            )
            _record_activity(
                db,
                project_id=project.id,
                event_type=event_type,
                description=f"Updated integration '{server.name}' in project '{project.name}'.",
                metadata={
                    "integration_id": str(integration.id),
                    "server_id": str(server.id),
                    "server_name": server.name,
                    "enabled": integration.enabled,
                    "changed_fields": sorted(changed_fields),
                },
            )
            db.commit()
        return _load_project_integration_with_relations(db, integration.id)


# ---------------------------------------------------------------------------
# Execution Jobs (read-only in Phase 3)
# ---------------------------------------------------------------------------


def list_jobs(
    db: Session,
    *,
    project_id: uuid.UUID | str | None = None,
    user_id: uuid.UUID | None = None,
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[ExecutionJob]:
    stmt = select(ExecutionJob)
    if user_id is not None:
        stmt = stmt.join(Project, ExecutionJob.project_id == Project.id).where(
            Project.user_id == user_id
        )
    if project_id is not None:
        pid = _normalize_uuid(project_id, "project")
        stmt = stmt.where(ExecutionJob.project_id == pid)
    if status is not None:
        stmt = stmt.where(ExecutionJob.status == status)
    stmt = stmt.order_by(ExecutionJob.created_at.desc())
    stmt = stmt.limit(limit).offset(offset)

    with _translate_db_errors(db, "list_jobs"):
        return list(db.execute(stmt).scalars().all())


def get_job(db: Session, job_id: uuid.UUID | str) -> ExecutionJob:
    jid = _normalize_uuid(job_id, "job")
    stmt = select(ExecutionJob).where(ExecutionJob.id == jid)
    with _translate_db_errors(db, "get_job"):
        job = db.execute(stmt).scalar_one_or_none()
    if job is None:
        raise ResourceNotFoundError("Execution job not found.")
    return job


# ---------------------------------------------------------------------------
# Local Agents & Phase 7 Execution Jobs
# ---------------------------------------------------------------------------


def list_local_agents(db: Session) -> list[LocalAgent]:
    stmt = select(LocalAgent).order_by(LocalAgent.updated_at.desc(), LocalAgent.id.asc())
    with _translate_db_errors(db, "list_local_agents"):
        return list(db.execute(stmt).scalars().all())


def get_local_agent(db: Session, agent_id: str) -> LocalAgent | None:
    cleaned = str(agent_id).strip()
    if not cleaned:
        return None
    stmt = select(LocalAgent).where(LocalAgent.id == cleaned)
    with _translate_db_errors(db, "get_local_agent"):
        return db.execute(stmt).scalar_one_or_none()


def upsert_local_agent(
    db: Session,
    *,
    agent_id: str,
    name: str = "",
    status: str = "online",
    agent_version: str = "",
    os_info: str = "",
    capabilities: Mapping[str, Any] | None = None,
    connected_at: datetime | None = None,
    last_heartbeat_at: datetime | None = None,
) -> LocalAgent:
    cleaned_id = str(agent_id).strip()
    if not cleaned_id:
        raise BadRequestError("agent_id must not be empty.")
    if status not in LOCAL_AGENT_STATUSES:
        raise BadRequestError(f"Invalid local agent status '{status}'.")

    now = datetime.now(UTC)
    safe_capabilities = (
        _sanitize_install_metadata(dict(capabilities))
        if isinstance(capabilities, Mapping)
        else {}
    )
    resolved_connected = connected_at or now
    resolved_heartbeat = last_heartbeat_at or now

    with _translate_db_errors(db, "upsert_local_agent"):
        agent = db.execute(select(LocalAgent).where(LocalAgent.id == cleaned_id)).scalar_one_or_none()
        if agent is None:
            agent = LocalAgent(
                id=cleaned_id,
                name=str(name).strip(),
                status=status,
                agent_version=str(agent_version).strip(),
                os_info=str(os_info).strip(),
                capabilities=safe_capabilities,
                connected_at=resolved_connected,
                last_heartbeat_at=resolved_heartbeat,
            )
            db.add(agent)
        else:
            if name:
                agent.name = str(name).strip()
            agent.status = status
            if agent_version:
                agent.agent_version = str(agent_version).strip()
            if os_info:
                agent.os_info = str(os_info).strip()
            if isinstance(capabilities, Mapping):
                agent.capabilities = safe_capabilities
            agent.connected_at = resolved_connected
            agent.last_heartbeat_at = resolved_heartbeat
            db.add(agent)

        db.commit()
        db.refresh(agent)
        return agent


def update_local_agent_heartbeat(
    db: Session,
    agent_id: str,
    *,
    heartbeat_at: datetime | None = None,
    status: str | None = None,
) -> LocalAgent | None:
    cleaned_id = str(agent_id).strip()
    if not cleaned_id:
        return None
    if status is not None and status not in LOCAL_AGENT_STATUSES:
        raise BadRequestError(f"Invalid local agent status '{status}'.")

    now = heartbeat_at or datetime.now(UTC)
    with _translate_db_errors(db, "update_local_agent_heartbeat"):
        agent = db.execute(select(LocalAgent).where(LocalAgent.id == cleaned_id)).scalar_one_or_none()
        if agent is None:
            return None
        agent.last_heartbeat_at = now
        if status is not None:
            agent.status = status
        elif agent.status == "offline":
            agent.status = "online"
        db.add(agent)
        db.commit()
        db.refresh(agent)
        return agent


def set_local_agent_status(
    db: Session,
    agent_id: str,
    status: str,
) -> LocalAgent | None:
    cleaned_id = str(agent_id).strip()
    if not cleaned_id:
        return None
    if status not in LOCAL_AGENT_STATUSES:
        raise BadRequestError(f"Invalid local agent status '{status}'.")

    with _translate_db_errors(db, "set_local_agent_status"):
        agent = db.execute(select(LocalAgent).where(LocalAgent.id == cleaned_id)).scalar_one_or_none()
        if agent is None:
            return None
        agent.status = status
        db.add(agent)
        db.commit()
        db.refresh(agent)
        return agent


def create_execution_job(
    db: Session,
    *,
    project_id: uuid.UUID | str,
    job_type: str = "installation",
    status: str = "queued",
    approval_status: str = "approved",
    setup_plan_id: uuid.UUID | str | None = None,
    server_id: uuid.UUID | str | None = None,
    agent_id: str | None = None,
    current_step: str = "",
    progress_pct: int = 0,
    result: Mapping[str, Any] | None = None,
    activity_event_type: str | None = "execution_job_created",
    activity_description: str | None = None,
    activity_metadata: Mapping[str, Any] | None = None,
) -> ExecutionJob:
    if status not in JOB_STATUSES:
        raise BadRequestError(f"Invalid execution job status '{status}'.")
    pid = _normalize_uuid(project_id, "project")
    resolved_plan_id = (
        _normalize_uuid(setup_plan_id, "setup plan") if setup_plan_id is not None else None
    )
    resolved_server_id = _normalize_uuid(server_id, "server") if server_id is not None else None
    clamped_progress = max(0, min(100, int(progress_pct)))

    job = ExecutionJob(
        project_id=pid,
        setup_plan_id=resolved_plan_id,
        server_id=resolved_server_id,
        agent_id=str(agent_id).strip() if agent_id else None,
        job_type=job_type,
        status=status,
        approval_status=approval_status,
        current_step=current_step,
        progress_pct=clamped_progress,
        logs=[],
        error_message="",
        result=dict(result) if isinstance(result, Mapping) else {},
    )
    with _translate_db_errors(db, "create_execution_job"):
        db.add(job)
        db.flush()
        if activity_event_type:
            meta: dict[str, Any] = {
                "job_id": str(job.id),
                "setup_plan_id": str(resolved_plan_id) if resolved_plan_id else None,
                "server_id": str(resolved_server_id) if resolved_server_id else None,
                "agent_id": job.agent_id,
                "status": job.status,
            }
            if activity_metadata:
                meta.update(dict(activity_metadata))
            _record_activity(
                db,
                project_id=pid,
                event_type=activity_event_type,
                description=activity_description or f"Created execution job '{job.id}'.",
                metadata=meta,
            )
        db.commit()
        db.refresh(job)
        return job


def update_execution_job_progress(
    db: Session,
    job_id: uuid.UUID | str,
    *,
    status: str | None = None,
    agent_id: str | None = None,
    current_step: str | None = None,
    progress_pct: int | None = None,
    log_entry: Mapping[str, Any] | None = None,
    error_message: str | None = None,
    result_patch: Mapping[str, Any] | None = None,
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
    activity_event_type: str | None = None,
    activity_description: str | None = None,
    activity_metadata: Mapping[str, Any] | None = None,
) -> ExecutionJob:
    jid = _normalize_uuid(job_id, "job")
    if status is not None and status not in JOB_STATUSES:
        raise BadRequestError(f"Invalid execution job status '{status}'.")

    with _translate_db_errors(db, "update_execution_job_progress"):
        job = db.execute(select(ExecutionJob).where(ExecutionJob.id == jid)).scalar_one_or_none()
        if job is None:
            raise ResourceNotFoundError("Execution job not found.")

        if status is not None:
            job.status = status
        if agent_id is not None and job.agent_id is None:
            job.agent_id = agent_id
        if current_step is not None:
            job.current_step = current_step
        if progress_pct is not None:
            job.progress_pct = max(0, min(100, int(progress_pct)))
        if log_entry is not None:
            logs = list(job.logs or [])
            logs.append(dict(log_entry))
            job.logs = logs
        if error_message is not None:
            job.error_message = error_message
        if result_patch:
            merged_result = dict(job.result or {})
            merged_result.update(dict(result_patch))
            job.result = merged_result
        if started_at is not None and job.started_at is None:
            job.started_at = started_at
        if completed_at is not None:
            job.completed_at = completed_at

        db.add(job)
        if activity_event_type:
            meta: dict[str, Any] = {
                "job_id": str(job.id),
                "setup_plan_id": str(job.setup_plan_id) if job.setup_plan_id else None,
                "server_id": str(job.server_id) if job.server_id else None,
                "agent_id": job.agent_id,
                "status": job.status,
            }
            if activity_metadata:
                meta.update(dict(activity_metadata))
            _record_activity(
                db,
                project_id=job.project_id,
                event_type=activity_event_type,
                description=activity_description or f"Execution job '{job.id}' updated.",
                metadata=meta,
            )
        db.commit()
        db.refresh(job)
        return job


def mark_installation_and_integration_completed(
    db: Session,
    *,
    project_id: uuid.UUID | str,
    server_id: uuid.UUID | str,
    installed_version: str | None = None,
    device_id: str | None = None,
) -> None:
    """Upsert installation as installed and project_integration as configured (no secrets)."""
    pid = _normalize_uuid(project_id, "project")
    sid = _normalize_uuid(server_id, "server")
    installation = get_or_create_installation(db, sid, device_id=device_id)

    with _translate_db_errors(db, "mark_installation_and_integration_completed"):
        installation.installation_status = "installed"
        if installed_version and str(installed_version).strip():
            installation.installed_version = str(installed_version).strip()
        db.add(installation)
        db.flush()

        existing = db.execute(
            select(ProjectIntegration).where(
                ProjectIntegration.project_id == pid,
                ProjectIntegration.installation_id == installation.id,
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                ProjectIntegration(
                    project_id=pid,
                    installation_id=installation.id,
                    enabled=True,
                    permissions={},
                    configuration_status="configured",
                )
            )
        else:
            existing.configuration_status = "configured"
            db.add(existing)
        db.commit()


# ---------------------------------------------------------------------------
# Project Analyses
# ---------------------------------------------------------------------------


def create_project_analysis(
    db: Session,
    project_id: uuid.UUID | str,
    analysis_dict: Mapping[str, Any],
    provider: str,
    model_name: str,
) -> ProjectAnalysis:
    project = get_project(db, project_id)
    cleaned_provider = str(provider).strip()
    cleaned_model = str(model_name).strip()
    if not cleaned_provider:
        raise BadRequestError("Provider name must not be empty.")
    if not cleaned_model:
        raise BadRequestError("Model name must not be empty.")
    if not isinstance(analysis_dict, Mapping):
        raise BadRequestError("Analysis payload must be a JSON object.")

    payload = dict(analysis_dict)
    record = ProjectAnalysis(
        project_id=project.id,
        analysis=payload,
        provider=cleaned_provider,
        model_name=cleaned_model,
    )
    categories = payload.get("integration_categories")
    safe_categories = list(categories) if isinstance(categories, list) else []

    with _translate_db_errors(db, "create_project_analysis"):
        db.add(record)
        db.flush()
        _record_activity(
            db,
            project_id=project.id,
            event_type="requirement_analysis_completed",
            description=(
                f"Completed requirement analysis for project '{project.name}' "
                f"using {cleaned_provider}/{cleaned_model}."
            ),
            metadata={
                "analysis_id": str(record.id),
                "provider": cleaned_provider,
                "model_name": cleaned_model,
                "project_type": payload.get("project_type"),
                "complexity": payload.get("complexity"),
                "integration_categories": safe_categories,
            },
        )
        db.commit()
        db.refresh(record)
    return record


def list_project_analyses(
    db: Session,
    project_id: uuid.UUID | str,
    *,
    limit: int = 20,
    offset: int = 0,
) -> list[ProjectAnalysis]:
    project = get_project(db, project_id)
    stmt = (
        select(ProjectAnalysis)
        .where(ProjectAnalysis.project_id == project.id)
        .order_by(ProjectAnalysis.created_at.desc(), ProjectAnalysis.id.desc())
        .limit(limit)
        .offset(offset)
    )
    with _translate_db_errors(db, "list_project_analyses"):
        return list(db.execute(stmt).scalars().all())


# ---------------------------------------------------------------------------
# Setup Plans (Phase 6)
# ---------------------------------------------------------------------------


def _load_setup_plan_with_server(db: Session, plan_id: uuid.UUID) -> SetupPlan:
    stmt = (
        select(SetupPlan)
        .options(joinedload(SetupPlan.server))
        .where(SetupPlan.id == plan_id)
    )
    plan = db.execute(stmt).scalar_one_or_none()
    if plan is None:
        raise ResourceNotFoundError("Setup plan not found.")
    return plan


def upsert_setup_plan(
    db: Session,
    *,
    project_id: uuid.UUID | str,
    server_id: uuid.UUID | str,
    analysis_id: uuid.UUID | str | None,
    status: str,
    setup_complexity: str,
    installation_method: str,
    plan_data: Mapping[str, Any],
    user_config: Mapping[str, Any],
    history_entry: Mapping[str, Any],
) -> SetupPlan:
    """Create or regenerate a setup plan on ``(project_id, server_id)``.

    Clears prior approval/rejection timestamps and notes when regenerating,
    appends ``history_entry`` to ``approval_history``, and records a safe
    activity log entry without secret values.
    """
    project = get_project(db, project_id)
    server = get_mcp_server(db, server_id)
    resolved_analysis_id = (
        _normalize_uuid(analysis_id, "analysis") if analysis_id is not None else None
    )
    entry = dict(history_entry)

    stmt = select(SetupPlan).where(
        SetupPlan.project_id == project.id,
        SetupPlan.server_id == server.id,
    )
    with _translate_db_errors(db, "upsert_setup_plan"):
        existing = db.execute(stmt).scalar_one_or_none()
        if existing is None:
            plan = SetupPlan(
                project_id=project.id,
                server_id=server.id,
                analysis_id=resolved_analysis_id,
                status=status,
                setup_complexity=setup_complexity,
                installation_method=installation_method,
                plan_data=dict(plan_data),
                user_config=dict(user_config),
                approval_history=[entry],
                approval_notes="",
                approved_at=None,
                rejected_at=None,
            )
            db.add(plan)
            db.flush()
            event_type = "setup_plan_generated"
            description = f"Generated setup plan for '{server.name}' in project '{project.name}'."
            target_id = plan.id
        else:
            if entry.get("action") == "created":
                entry["action"] = "regenerated"
            history = list(existing.approval_history or [])
            history.append(entry)
            existing.analysis_id = resolved_analysis_id
            existing.status = status
            existing.setup_complexity = setup_complexity
            existing.installation_method = installation_method
            existing.plan_data = dict(plan_data)
            existing.user_config = dict(user_config)
            existing.approval_history = history
            existing.approval_notes = ""
            existing.approved_at = None
            existing.rejected_at = None
            db.add(existing)
            db.flush()
            event_type = "setup_plan_regenerated"
            description = f"Regenerated setup plan for '{server.name}' in project '{project.name}'."
            target_id = existing.id

        _record_activity(
            db,
            project_id=project.id,
            event_type=event_type,
            description=description,
            metadata={
                "plan_id": str(target_id),
                "server_id": str(server.id),
                "server_name": server.name,
                "analysis_id": str(resolved_analysis_id) if resolved_analysis_id else None,
                "status": status,
                "setup_complexity": setup_complexity,
                "installation_method": installation_method,
            },
        )
        db.commit()
        return _load_setup_plan_with_server(db, target_id)


def list_setup_plans_for_project(
    db: Session,
    project_id: uuid.UUID | str,
    status: str | None = None,
) -> list[SetupPlan]:
    """Return setup plans for a project ordered by ``updated_at DESC``."""
    project = get_project(db, project_id)
    stmt = (
        select(SetupPlan)
        .options(joinedload(SetupPlan.server))
        .where(SetupPlan.project_id == project.id)
    )
    if status is not None:
        if status not in SETUP_PLAN_STATUSES:
            raise BadRequestError(f"Invalid setup plan status '{status}'.")
        stmt = stmt.where(SetupPlan.status == status)
    stmt = stmt.order_by(SetupPlan.updated_at.desc(), SetupPlan.id.desc())

    with _translate_db_errors(db, "list_setup_plans_for_project"):
        return list(db.execute(stmt).scalars().unique().all())


def get_setup_plan(db: Session, plan_id: uuid.UUID | str) -> SetupPlan:
    """Fetch a single setup plan by ID with its ``server`` eager-loaded."""
    pid = _normalize_uuid(plan_id, "setup plan")
    with _translate_db_errors(db, "get_setup_plan"):
        return _load_setup_plan_with_server(db, pid)


def save_setup_plan_edit(
    db: Session,
    plan_id: uuid.UUID | str,
    *,
    plan_data: Mapping[str, Any],
    user_config: Mapping[str, Any],
    status: str,
    setup_complexity: str,
    history_entry: Mapping[str, Any],
) -> SetupPlan:
    """Persist validated non-secret edits and invalidate any prior approval/rejection."""
    pid = _normalize_uuid(plan_id, "setup plan")
    with _translate_db_errors(db, "save_setup_plan_edit"):
        plan = _load_setup_plan_with_server(db, pid)
        history = list(plan.approval_history or [])
        history.append(dict(history_entry))
        plan.plan_data = dict(plan_data)
        plan.user_config = dict(user_config)
        plan.status = status
        plan.setup_complexity = setup_complexity
        plan.approval_history = history
        plan.approved_at = None
        plan.rejected_at = None
        db.add(plan)
        db.flush()

        _record_activity(
            db,
            project_id=plan.project_id,
            event_type="setup_plan_updated",
            description=f"Updated setup plan configuration for '{plan.server.name}'.",
            metadata={
                "plan_id": str(plan.id),
                "server_id": str(plan.server_id),
                "server_name": plan.server.name,
                "status": status,
                "setup_complexity": setup_complexity,
                "edited_keys": sorted(str(k) for k in user_config),
            },
        )
        db.commit()
        return _load_setup_plan_with_server(db, plan.id)


def record_setup_plan_decision(
    db: Session,
    plan_id: uuid.UUID | str,
    *,
    status: str,
    notes: str,
    history_entry: Mapping[str, Any],
) -> SetupPlan:
    """Record a human approval or rejection without installing or executing anything."""
    if status not in {"approved", "rejected"}:
        raise BadRequestError("Setup plan decision status must be 'approved' or 'rejected'.")
    pid = _normalize_uuid(plan_id, "setup plan")
    now = datetime.now(UTC)

    with _translate_db_errors(db, "record_setup_plan_decision"):
        plan = _load_setup_plan_with_server(db, pid)
        history = list(plan.approval_history or [])
        history.append(dict(history_entry))
        plan.status = status
        plan.approval_notes = notes
        plan.approval_history = history
        if status == "approved":
            plan.approved_at = now
            plan.rejected_at = None
            event_type = "setup_plan_approved"
            description = (
                f"Approved setup plan for '{plan.server.name}' "
                "(no installation executed in Phase 6)."
            )
        else:
            plan.rejected_at = now
            plan.approved_at = None
            event_type = "setup_plan_rejected"
            description = f"Rejected setup plan for '{plan.server.name}'."
        db.add(plan)
        db.flush()

        _record_activity(
            db,
            project_id=plan.project_id,
            event_type=event_type,
            description=description,
            metadata={
                "plan_id": str(plan.id),
                "server_id": str(plan.server_id),
                "server_name": plan.server.name,
                "status": status,
                "installation_method": plan.installation_method,
            },
        )
        db.commit()
        return _load_setup_plan_with_server(db, plan.id)


# ---------------------------------------------------------------------------
# Activity Logs
# ---------------------------------------------------------------------------


def list_activity_logs(
    db: Session,
    *,
    project_id: uuid.UUID | str | None = None,
    user_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ActivityLog]:
    stmt = select(ActivityLog)
    if user_id is not None:
        stmt = stmt.outerjoin(Project, ActivityLog.project_id == Project.id).where(
            or_(
                Project.user_id == user_id,
                and_(
                    ActivityLog.project_id.is_(None),
                    ActivityLog.metadata_["user_id"].as_string() == str(user_id),
                ),
            )
        )
    if project_id is not None:
        pid = _normalize_uuid(project_id, "project")
        stmt = stmt.where(ActivityLog.project_id == pid)
    stmt = stmt.order_by(ActivityLog.created_at.desc())
    stmt = stmt.limit(limit).offset(offset)

    with _translate_db_errors(db, "list_activity_logs"):
        return list(db.execute(stmt).scalars().all())


# ---------------------------------------------------------------------------
# Phase 8: MCP Health Checks, Credentials Metadata, and Discovered Tools
# ---------------------------------------------------------------------------


def get_latest_setup_plan_for_server(
    db: Session,
    server_id: uuid.UUID | str,
    *,
    project_id: uuid.UUID | str | None = None,
) -> SetupPlan | None:
    """Return the most recently updated SetupPlan for ``server_id`` (optionally scoped)."""
    sid = _normalize_uuid(server_id, "server")
    stmt = (
        select(SetupPlan)
        .options(joinedload(SetupPlan.server))
        .where(SetupPlan.server_id == sid)
    )
    if project_id is not None:
        pid = _normalize_uuid(project_id, "project")
        stmt = stmt.where(SetupPlan.project_id == pid)
    stmt = stmt.order_by(SetupPlan.updated_at.desc()).limit(1)
    with _translate_db_errors(db, "get_latest_setup_plan_for_server"):
        return db.execute(stmt).scalar_one_or_none()


def list_health_checks_for_installation(
    db: Session,
    installation_id: uuid.UUID | str,
    *,
    limit: int = 20,
) -> list[MCPHealthCheck]:
    """Return recent health check probes for an installation ordered newest-first."""
    iid = _normalize_uuid(installation_id, "installation")
    stmt = (
        select(MCPHealthCheck)
        .where(MCPHealthCheck.installation_id == iid)
        .order_by(MCPHealthCheck.checked_at.desc())
        .limit(limit)
    )
    with _translate_db_errors(db, "list_health_checks_for_installation"):
        return list(db.execute(stmt).scalars().all())


def record_health_check_result(
    db: Session,
    *,
    installation_id: uuid.UUID | str,
    agent_id: str | None,
    connection_status: str,
    transport: str = "",
    latency_ms: int | None = None,
    initialized_ok: bool = False,
    error_message: str = "",
    health_message: str | None = None,
    checked_at: datetime | None = None,
    project_id: uuid.UUID | str | None = None,
    server_name: str = "",
) -> tuple[Installation, MCPHealthCheck]:
    """Persist an MCP health check probe, update installation status, and log transitions."""
    from app.services.execution_service import redact_text

    if connection_status not in CONNECTION_STATUSES:
        raise BadRequestError(f"Invalid connection status '{connection_status}'.")

    iid = _normalize_uuid(installation_id, "installation")
    pid = _normalize_uuid(project_id, "project") if project_id is not None else None
    now = checked_at or datetime.now(UTC)

    safe_error = redact_text(str(error_message or "").strip())[:1000]
    safe_health_msg = redact_text(
        str(health_message if health_message is not None else safe_error).strip()
    )[:1000]
    if not safe_health_msg:
        if connection_status == "connected":
            safe_health_msg = "MCP server initialized and responding."
        elif connection_status == "unhealthy":
            safe_health_msg = safe_error or "MCP server failed health probe."
        else:
            safe_health_msg = safe_error or "MCP server is disconnected."

    safe_latency: int | None = None
    if latency_ms is not None and not isinstance(latency_ms, bool):
        try:
            safe_latency = max(0, int(latency_ms))
        except (TypeError, ValueError):
            safe_latency = None

    with _translate_db_errors(db, "record_health_check_result"):
        installation = db.execute(
            select(Installation).where(Installation.id == iid)
        ).scalar_one_or_none()
        if installation is None:
            raise ResourceNotFoundError("Installation not found.")

        previous_status = installation.connection_status
        installation.connection_status = connection_status
        installation.health_message = safe_health_msg
        installation.last_health_check_at = now
        if connection_status == "connected":
            installation.last_healthy_at = now

        resolved_agent_id: str | None = None
        if agent_id and str(agent_id).strip():
            candidate = str(agent_id).strip()
            exists = db.execute(
                select(LocalAgent.id).where(LocalAgent.id == candidate)
            ).scalar_one_or_none()
            if exists is not None:
                resolved_agent_id = candidate

        check = MCPHealthCheck(
            installation_id=installation.id,
            agent_id=resolved_agent_id,
            connection_status=connection_status,
            transport=str(transport or "").strip()[:64],
            latency_ms=safe_latency,
            initialized_ok=bool(initialized_ok),
            error_message=safe_error,
            checked_at=now,
        )
        db.add(installation)
        db.add(check)

        if previous_status != connection_status:
            event_type = f"mcp_{connection_status}"
            label = server_name or str(installation.server_id)
            _record_activity(
                db,
                project_id=pid,
                event_type=event_type,
                description=(
                    f"MCP server '{label}' status changed from "
                    f"'{previous_status}' to '{connection_status}'."
                ),
                metadata={
                    "server_id": str(installation.server_id),
                    "installation_id": str(installation.id),
                    "agent_id": resolved_agent_id,
                    "previous_status": previous_status,
                    "connection_status": connection_status,
                    "transport": check.transport,
                    "latency_ms": safe_latency,
                    "initialized_ok": bool(initialized_ok),
                    "error_message": safe_error,
                },
            )

        db.commit()
        db.refresh(installation)
        db.refresh(check)
        return installation, check


def update_installation_credential_requirements(
    db: Session,
    installation_id: uuid.UUID | str,
    requirements: Sequence[Mapping[str, Any]],
) -> Installation:
    """Persist ONLY non-secret credential requirement metadata on the installation."""
    iid = _normalize_uuid(installation_id, "installation")
    sanitized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in requirements:
        if not isinstance(item, Mapping):
            continue
        name = str(item.get("name") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        sanitized.append(
            {
                "name": name,
                "required": bool(item.get("required", True)),
                "present": bool(item.get("present", False)),
                "backend": str(item.get("backend") or "keyring").strip() or "keyring",
            }
        )

    with _translate_db_errors(db, "update_installation_credential_requirements"):
        installation = db.execute(
            select(Installation).where(Installation.id == iid)
        ).scalar_one_or_none()
        if installation is None:
            raise ResourceNotFoundError("Installation not found.")
        installation.credential_requirements = sanitized
        db.add(installation)
        db.commit()
        db.refresh(installation)
        return installation


def list_server_tools(
    db: Session,
    server_id: uuid.UUID | str,
) -> list[MCPTool]:
    """List persisted MCP tools for ``server_id`` ordered alphabetically."""
    sid = _normalize_uuid(server_id, "server")
    stmt = (
        select(MCPTool)
        .where(MCPTool.server_id == sid)
        .order_by(MCPTool.tool_name.asc())
    )
    with _translate_db_errors(db, "list_server_tools"):
        return list(db.execute(stmt).scalars().all())


def mark_server_tools_stale(
    db: Session,
    server_id: uuid.UUID | str,
) -> int:
    """Mark currently discovered tools for ``server_id`` as ``stale``."""
    sid = _normalize_uuid(server_id, "server")
    with _translate_db_errors(db, "mark_server_tools_stale"):
        tools = list(
            db.execute(
                select(MCPTool).where(
                    MCPTool.server_id == sid,
                    MCPTool.discovery_status == "discovered",
                )
            )
            .scalars()
            .all()
        )
        for tool in tools:
            tool.discovery_status = "stale"
            db.add(tool)
        if tools:
            db.commit()
        return len(tools)


def replace_server_tools(
    db: Session,
    *,
    server_id: uuid.UUID | str,
    installation_id: uuid.UUID | str | None,
    tools: Sequence[Mapping[str, Any]],
    synced_at: datetime | None = None,
    project_id: uuid.UUID | str | None = None,
    server_name: str = "",
) -> tuple[Installation | None, list[MCPTool]]:
    """Replace discovered MCP tools for ``server_id``, update installation count, and log."""
    from app.services.execution_service import redact_payload, redact_text

    sid = _normalize_uuid(server_id, "server")
    iid = _normalize_uuid(installation_id, "installation") if installation_id is not None else None
    pid = _normalize_uuid(project_id, "project") if project_id is not None else None
    now = synced_at or datetime.now(UTC)

    normalized_tools: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for raw_tool in tools:
        if not isinstance(raw_tool, Mapping):
            continue
        tool_name = str(raw_tool.get("name") or raw_tool.get("tool_name") or "").strip()
        if not tool_name or tool_name in seen_names:
            continue
        seen_names.add(tool_name)
        description = redact_text(str(raw_tool.get("description") or "").strip())[:2000]
        raw_schema = raw_tool.get("inputSchema") or raw_tool.get("input_schema") or {}
        if not isinstance(raw_schema, Mapping):
            raw_schema = {}
        sanitized_schema = redact_payload(_sanitize_install_metadata(dict(raw_schema)))
        if not isinstance(sanitized_schema, dict):
            sanitized_schema = {}
        status_raw = str(raw_tool.get("discovery_status") or "discovered").strip()
        discovery_status = (
            status_raw if status_raw in TOOL_DISCOVERY_STATUSES else "discovered"
        )
        normalized_tools.append(
            {
                "tool_name": tool_name,
                "description": description,
                "input_schema": sanitized_schema,
                "discovery_status": discovery_status,
            }
        )

    with _translate_db_errors(db, "replace_server_tools"):
        db.execute(delete(MCPTool).where(MCPTool.server_id == sid))
        inserted: list[MCPTool] = []
        for item in normalized_tools:
            row = MCPTool(
                server_id=sid,
                installation_id=iid,
                tool_name=item["tool_name"],
                description=item["description"],
                input_schema=item["input_schema"],
                discovery_status=item["discovery_status"],
                discovered_at=now,
            )
            db.add(row)
            inserted.append(row)

        installation: Installation | None = None
        if iid is not None:
            installation = db.execute(
                select(Installation).where(Installation.id == iid)
            ).scalar_one_or_none()
            if installation is not None:
                installation.tools_count = len(inserted)
                installation.tools_last_synced_at = now
                db.add(installation)

        label = server_name or str(sid)
        _record_activity(
            db,
            project_id=pid,
            event_type="mcp_tools_discovered",
            description=f"Discovered {len(inserted)} tool(s) for MCP server '{label}'.",
            metadata={
                "server_id": str(sid),
                "installation_id": str(iid) if iid else None,
                "tools_count": len(inserted),
                "tool_names": [t["tool_name"] for t in normalized_tools[:50]],
            },
        )
        db.commit()
        for row in inserted:
            db.refresh(row)
        if installation is not None:
            db.refresh(installation)
        return installation, inserted


# ---------------------------------------------------------------------------
# Phase 9: AI Task Orchestration
# ---------------------------------------------------------------------------

_AGENT_TASK_RUN_UPDATE_FIELDS = frozenset(
    {
        "status",
        "provider",
        "model_name",
        "plan_summary",
        "execution_plan",
        "approval_status",
        "approved_snapshot_hash",
        "approval_notes",
        "approved_at",
        "rejected_at",
        "current_step_index",
        "final_summary",
        "error_message",
        "started_at",
        "completed_at",
    }
)
_AGENT_TASK_STEP_UPDATE_FIELDS = frozenset(
    {
        "status",
        "approval_status",
        "output_data",
        "raw_text_output",
        "error_message",
        "started_at",
        "completed_at",
    }
)


def record_project_activity(
    db: Session,
    *,
    project_id: uuid.UUID | str | None,
    event_type: str,
    description: str,
    metadata: dict[str, Any] | None = None,
) -> ActivityLog:
    """Append an activity log entry for a project and commit."""
    pid = _normalize_uuid(project_id, "project") if project_id is not None else None
    with _translate_db_errors(db, "record_project_activity"):
        entry = _record_activity(
            db,
            project_id=pid,
            event_type=event_type,
            description=description,
            metadata=metadata,
        )
        db.commit()
        db.refresh(entry)
        return entry


def list_discovered_tools_for_project(
    db: Session,
    project_id: uuid.UUID | str,
) -> list[DiscoveredToolContext]:
    """Return normalized DiscoveredToolContext rows for all project-linked MCP servers."""
    from app.orchestration.schemas import DiscoveredToolContext

    pid = _normalize_uuid(project_id, "project")
    stmt = (
        select(MCPTool, MCPServer, Installation, ProjectIntegration)
        .join(MCPServer, MCPTool.server_id == MCPServer.id)
        .join(Installation, Installation.server_id == MCPServer.id)
        .join(
            ProjectIntegration,
            ProjectIntegration.installation_id == Installation.id,
        )
        .where(
            ProjectIntegration.project_id == pid,
            MCPTool.discovery_status == "discovered",
        )
        .order_by(MCPServer.name.asc(), MCPTool.tool_name.asc())
    )
    with _translate_db_errors(db, "list_discovered_tools_for_project"):
        rows = db.execute(stmt).all()

    seen: set[tuple[str, str]] = set()
    contexts: list[DiscoveredToolContext] = []
    for tool, server, installation, integration in rows:
        key = (str(server.id), tool.tool_name)
        if key in seen:
            continue
        seen.add(key)
        contexts.append(
            DiscoveredToolContext(
                server_id=str(server.id),
                server_name=server.name,
                connection_status=installation.connection_status,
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
    """Look up the persisted JSON input_schema for a specific (server_id, tool_name)."""
    if server_id is None or not tool_name:
        return {}
    sid = _normalize_uuid(server_id, "server")
    stmt = select(MCPTool.input_schema).where(
        MCPTool.server_id == sid,
        MCPTool.tool_name == tool_name,
    )
    with _translate_db_errors(db, "get_mcp_tool_schema"):
        schema = db.execute(stmt).scalar_one_or_none()
    return dict(schema) if isinstance(schema, Mapping) else {}


def create_agent_task_run(
    db: Session,
    *,
    project_id: uuid.UUID | str,
    user_task: str,
    status: str = "pending",
    provider: str = "",
    model_name: str = "",
    plan_summary: str = "",
    execution_plan: dict[str, Any] | None = None,
    approval_status: str = "pending",
    approved_snapshot_hash: str = "",
    error_message: str = "",
    steps: Sequence[Mapping[str, Any]] = (),
    activity_event: tuple[str, str, dict[str, Any]] | None = None,
) -> AgentTaskRun:
    """Persist an AgentTaskRun with its ordered AgentTaskStep rows."""
    pid = _normalize_uuid(project_id, "project")
    if status not in AGENT_TASK_RUN_STATUSES:
        raise BadRequestError(f"Invalid task run status '{status}'.")
    if approval_status not in APPROVAL_STATUSES:
        raise BadRequestError(f"Invalid approval status '{approval_status}'.")

    cleaned_task = str(user_task or "").strip()
    if not cleaned_task:
        raise BadRequestError("User task cannot be empty.")

    run = AgentTaskRun(
        project_id=pid,
        user_task=cleaned_task,
        status=status,
        provider=str(provider or "").strip(),
        model_name=str(model_name or "").strip(),
        plan_summary=str(plan_summary or "").strip(),
        execution_plan=dict(execution_plan or {}),
        approval_status=approval_status,
        approved_snapshot_hash=str(approved_snapshot_hash or "").strip(),
        error_message=str(error_message or "").strip(),
    )

    with _translate_db_errors(db, "create_agent_task_run"):
        db.add(run)
        db.flush()

        for step_data in steps:
            step_type = str(step_data.get("step_type") or "tool_call")
            if step_type not in AGENT_TASK_STEP_TYPES:
                raise BadRequestError(f"Invalid step_type '{step_type}'.")
            op_cat = str(step_data.get("operation_category") or "uncertain")
            if op_cat not in OPERATION_CATEGORIES:
                raise BadRequestError(f"Invalid operation_category '{op_cat}'.")
            step_approval = str(step_data.get("approval_status") or "pending")
            if step_approval not in APPROVAL_STATUSES:
                raise BadRequestError(f"Invalid step approval_status '{step_approval}'.")
            step_status = str(step_data.get("status") or "pending")
            if step_status not in AGENT_TASK_STEP_STATUSES:
                raise BadRequestError(f"Invalid step status '{step_status}'.")

            raw_server_id = step_data.get("server_id")
            sid = _normalize_uuid(raw_server_id, "server") if raw_server_id else None

            step_row = AgentTaskStep(
                run_id=run.id,
                step_index=int(step_data["step_index"]),
                title=str(step_data.get("title") or "Step").strip() or "Step",
                step_type=step_type,
                server_id=sid,
                tool_name=str(step_data.get("tool_name") or "").strip(),
                arguments=dict(step_data.get("arguments") or {}),
                depends_on=[int(dep) for dep in (step_data.get("depends_on") or [])],
                operation_category=op_cat,
                requires_approval=bool(step_data.get("requires_approval", True)),
                approval_status=step_approval,
                selection_reason=str(step_data.get("selection_reason") or "").strip(),
                expected_effect=str(step_data.get("expected_effect") or "").strip(),
                status=step_status,
            )
            db.add(step_row)

        if activity_event is not None:
            event_type, description, metadata = activity_event
            _record_activity(
                db,
                project_id=pid,
                event_type=event_type,
                description=description,
                metadata=metadata,
            )

        db.commit()

    return get_agent_task_run(db, run.id)


def get_agent_task_run(
    db: Session,
    run_id: uuid.UUID | str,
) -> AgentTaskRun:
    """Fetch an AgentTaskRun with its steps and step servers eager-loaded."""
    rid = _normalize_uuid(run_id, "agent task run")
    stmt = (
        select(AgentTaskRun)
        .options(joinedload(AgentTaskRun.steps).joinedload(AgentTaskStep.server))
        .where(AgentTaskRun.id == rid)
    )
    with _translate_db_errors(db, "get_agent_task_run"):
        run = db.execute(stmt).unique().scalar_one_or_none()
    if run is None:
        raise ResourceNotFoundError("Agent task run not found.")
    return run


def list_agent_task_runs(
    db: Session,
    project_id: uuid.UUID | str,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[AgentTaskRun]:
    """List AgentTaskRun records for a project, newest first, with eager-loaded steps."""
    pid = _normalize_uuid(project_id, "project")
    stmt = (
        select(AgentTaskRun)
        .options(joinedload(AgentTaskRun.steps).joinedload(AgentTaskStep.server))
        .where(AgentTaskRun.project_id == pid)
        .order_by(AgentTaskRun.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    with _translate_db_errors(db, "list_agent_task_runs"):
        return list(db.execute(stmt).unique().scalars().all())


def update_agent_task_run(
    db: Session,
    run_id: uuid.UUID | str,
    **fields: Any,
) -> AgentTaskRun:
    """Update allowed fields on an AgentTaskRun and return the refreshed run."""
    rid = _normalize_uuid(run_id, "agent task run")
    if "status" in fields and fields["status"] not in AGENT_TASK_RUN_STATUSES:
        raise BadRequestError(f"Invalid task run status '{fields['status']}'.")
    if "approval_status" in fields and fields["approval_status"] not in APPROVAL_STATUSES:
        raise BadRequestError(f"Invalid approval status '{fields['approval_status']}'.")

    with _translate_db_errors(db, "update_agent_task_run"):
        run = db.execute(
            select(AgentTaskRun).where(AgentTaskRun.id == rid)
        ).scalar_one_or_none()
        if run is None:
            raise ResourceNotFoundError("Agent task run not found.")

        for key, value in fields.items():
            if key in _AGENT_TASK_RUN_UPDATE_FIELDS:
                setattr(run, key, value)

        db.add(run)
        db.commit()

    return get_agent_task_run(db, rid)


def update_agent_task_step(
    db: Session,
    step_id: uuid.UUID | str,
    **fields: Any,
) -> AgentTaskStep:
    """Update allowed fields on an AgentTaskStep."""
    sid = _normalize_uuid(step_id, "agent task step")
    if "status" in fields and fields["status"] not in AGENT_TASK_STEP_STATUSES:
        raise BadRequestError(f"Invalid step status '{fields['status']}'.")
    if "approval_status" in fields and fields["approval_status"] not in APPROVAL_STATUSES:
        raise BadRequestError(f"Invalid step approval status '{fields['approval_status']}'.")

    with _translate_db_errors(db, "update_agent_task_step"):
        step = db.execute(
            select(AgentTaskStep).where(AgentTaskStep.id == sid)
        ).scalar_one_or_none()
        if step is None:
            raise ResourceNotFoundError("Agent task step not found.")

        for key, value in fields.items():
            if key in _AGENT_TASK_STEP_UPDATE_FIELDS:
                setattr(step, key, value)

        db.add(step)
        db.commit()
        db.refresh(step)
        return step
