"""Phase 7 execution job orchestration, approval enforcement, and secret redaction."""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from app.db.session import Session

from app.core.config import settings
from app.core.errors import BadRequestError, ConflictError, ResourceNotFoundError
from app.models.entities import JOB_STATUSES, ExecutionJob
from app.schemas.execution import (
    AgentsStatusResponse,
    CreateExecutionJobRequest,
    LocalAgentRead,
)
from app.services import repositories
from app.services.agent_hub import AgentHub, agent_hub

logger = logging.getLogger(__name__)

REDACTED = "[REDACTED]"

ACTIVE_STATUSES: frozenset[str] = frozenset(
    {"agent_connected", "validating", "installing", "configuring", "verifying", "running"}
)
STARTED_STATUSES: frozenset[str] = frozenset(
    {"validating", "installing", "configuring", "verifying", "running"}
)
TERMINAL_STATUSES: frozenset[str] = frozenset({"completed", "failed", "cancelled", "succeeded"})
ALLOWED_AGENT_UPDATE_STATUSES: frozenset[str] = frozenset(JOB_STATUSES)

_SECRET_VALUE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Credentialed URLs across any scheme (postgres://, mysql://, redis://, mongodb+srv://, amqp://, https://, etc.)
    (
        re.compile(r"(?i)([a-z][a-z0-9+.-]*://)[^\s:@/\"']*:[^\s@/\"']+(@)"),
        rf"\1{REDACTED}:{REDACTED}\2",
    ),
    # Authorization Bearer tokens
    (
        re.compile(r"(?i)\b(Bearer\s+)(?!\[REDACTED\])[^\s\"',;}\]]+"),
        rf"\1{REDACTED}",
    ),
    # Env-style and key/value secret assignments: *_API_KEY=..., *_TOKEN=..., *_SECRET=..., *_PASSWORD=..., *_PASSWD=..., *_CREDENTIAL=...
    (
        re.compile(
            r"(?i)\b(?!max_tokens\b|prompt_tokens\b|completion_tokens\b|total_tokens\b)"
            r"(?![A-Z0-9_]*(?:_count|_length|_configured|_enabled|_present|_status|_limit)\b)"
            r"([A-Z0-9_]*(?:API_KEY|APIKEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL)[A-Z0-9_]*[\"']?\s*[:=]\s*)"
            r"(?!\[REDACTED\])(?:\"[^\"]*\"|'[^']*'|[^\s,;}\]]+)"
        ),
        rf"\1{REDACTED}",
    ),
    # Well-known API token and key formats
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"), REDACTED),
    (re.compile(r"\bgsk_[A-Za-z0-9_-]{8,}\b"), REDACTED),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}"), REDACTED),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{8,}\b"), REDACTED),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{8,}\b"), REDACTED),
    (re.compile(r"\bxox[bpaors]-[A-Za-z0-9-]{8,}\b"), REDACTED),
    (re.compile(r"\bAKIA[0-9A-Z]{12,}\b"), REDACTED),
    # JWTs
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
        REDACTED,
    ),
)

_SECRET_KEY_MARKERS: tuple[str, ...] = (
    "api_key",
    "apikey",
    "token",
    "secret",
    "password",
    "passwd",
    "pwd",
    "authorization",
    "cookie",
    "credential",
    "private_key",
    "dsn",
    "database_url",
    "connection_string",
    "auth_header",
    "bearer",
)

_NON_SECRET_KEY_EXACT: frozenset[str] = frozenset(
    {"max_tokens", "prompt_tokens", "completion_tokens", "total_tokens"}
)
_NON_SECRET_KEY_SUFFIXES: tuple[str, ...] = (
    "_count",
    "_length",
    "_configured",
    "_enabled",
    "_present",
    "_status",
    "_limit",
)

_PLACEHOLDER_RE = re.compile(r"^<[A-Z][A-Z0-9_]*>$")


def _extra_known_secrets() -> list[str]:
    extras: list[str] = []
    if settings.local_agent_token.strip():
        extras.append(settings.local_agent_token.strip())
    if settings.openai_api_key.strip():
        extras.append(settings.openai_api_key.strip())
    return extras


def _is_secret_key(key: Any) -> bool:
    normalized = str(key).strip().lower().replace("-", "_")
    if not normalized or normalized in _NON_SECRET_KEY_EXACT:
        return False
    if normalized.endswith(_NON_SECRET_KEY_SUFFIXES):
        return False
    return any(marker in normalized for marker in _SECRET_KEY_MARKERS)


def redact_text(text: str, extra_secrets: Sequence[str] = ()) -> str:
    """Strip secret patterns and configured runtime secrets from free-form text."""
    if not text:
        return text

    redacted = text
    combined_extras = sorted(
        {
            s
            for s in (*_extra_known_secrets(), *extra_secrets)
            if isinstance(s, str) and s
        },
        key=len,
        reverse=True,
    )
    for secret in combined_extras:
        if secret in redacted:
            redacted = redacted.replace(secret, REDACTED)

    for pattern, replacement in _SECRET_VALUE_PATTERNS:
        redacted = pattern.sub(replacement, redacted)

    return redacted


def redact_payload(obj: Any, extra_secrets: Sequence[str] = ()) -> Any:
    """Recursively redact secret keys and secret-bearing string values before persistence."""
    if isinstance(obj, str):
        return redact_text(obj, extra_secrets=extra_secrets)

    if isinstance(obj, Mapping):
        sanitized: dict[str, Any] = {}
        for key, value in obj.items():
            key_str = str(key)
            if _is_secret_key(key_str):
                if (
                    value is None
                    or isinstance(value, bool)
                    or (isinstance(value, str) and (not value or _PLACEHOLDER_RE.fullmatch(value)))
                ):
                    sanitized[key_str] = value
                else:
                    sanitized[key_str] = REDACTED
            else:
                sanitized[key_str] = redact_payload(value, extra_secrets=extra_secrets)
        return sanitized

    if isinstance(obj, list):
        return [redact_payload(item, extra_secrets=extra_secrets) for item in obj]

    if isinstance(obj, tuple):
        return [redact_payload(item, extra_secrets=extra_secrets) for item in obj]

    return obj


def _strip_secret_keys_for_dispatch(obj: Any) -> Any:
    """Remove secret-keyed non-placeholder values before dispatching payloads over WS."""
    if isinstance(obj, str):
        return redact_text(obj)

    if isinstance(obj, Mapping):
        cleaned: dict[str, Any] = {}
        for key, value in obj.items():
            key_str = str(key)
            if _is_secret_key(key_str):
                if isinstance(value, str) and _PLACEHOLDER_RE.fullmatch(value.strip()):
                    cleaned[key_str] = value.strip()
                elif value is None or isinstance(value, bool):
                    cleaned[key_str] = value
                # Drop any raw secret value entirely from outbound dispatch payloads.
                continue
            cleaned[key_str] = _strip_secret_keys_for_dispatch(value)
        return cleaned

    if isinstance(obj, list):
        return [_strip_secret_keys_for_dispatch(item) for item in obj]

    return obj


def _parse_progress(raw: Any) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        numeric = float(raw)
    except (TypeError, ValueError):
        return None
    return max(0, min(100, round(numeric)))


async def create_and_dispatch_job(
    db: Session,
    project_id: uuid.UUID | str,
    payload: CreateExecutionJobRequest,
    *,
    hub: AgentHub | None = None,
) -> ExecutionJob:
    """Validate explicit setup-plan approval, persist an ExecutionJob, and dispatch if online."""
    project = repositories.get_project(db, project_id)
    setup_plan = repositories.get_setup_plan(db, payload.setup_plan_id)

    if setup_plan.project_id != project.id:
        raise ResourceNotFoundError("Setup plan not found for this project.")

    # STRICT HUMAN APPROVAL CHECK: never execute draft, needs_information, under_review, or rejected plans.
    if setup_plan.status != "approved":
        raise ConflictError("Only explicitly approved setup plans can be executed.")

    target_hub = hub or agent_hub
    selected_agent_id = target_hub.select_agent(payload.agent_id)
    server_name = setup_plan.server.name if setup_plan.server is not None else ""

    job = repositories.create_execution_job(
        db,
        project_id=project.id,
        job_type="installation",
        status="queued",
        approval_status="approved",
        setup_plan_id=setup_plan.id,
        server_id=setup_plan.server_id,
        agent_id=selected_agent_id,
        current_step="Queued for Local Agent",
        progress_pct=0,
        result={
            "target_client": payload.target_client,
            "overwrite_approved": payload.overwrite_approved,
        },
        activity_event_type="execution_job_created",
        activity_description=(
            f"Queued installation job for '{server_name or setup_plan.server_id}' "
            f"in project '{project.name}'."
        ),
        activity_metadata={
            "server_name": server_name,
            "target_client": payload.target_client,
        },
    )

    if selected_agent_id is None:
        return job

    dispatch_payload: dict[str, Any] = {
        "type": "execute_job",
        "job_id": str(job.id),
        "project_id": str(project.id),
        "setup_plan_id": str(setup_plan.id),
        "server_id": str(setup_plan.server_id),
        "server_name": server_name,
        "approval_status": "approved",
        "approved_at": setup_plan.approved_at.isoformat() if setup_plan.approved_at else None,
        "plan_data": _strip_secret_keys_for_dispatch(setup_plan.plan_data or {}),
        "user_config": _strip_secret_keys_for_dispatch(setup_plan.user_config or {}),
        "target_client": payload.target_client,
        "overwrite_approved": payload.overwrite_approved,
    }

    dispatched = await target_hub.dispatch_job(selected_agent_id, dispatch_payload)
    if dispatched:
        return repositories.update_execution_job_progress(
            db,
            job.id,
            status="agent_connected",
            agent_id=selected_agent_id,
            current_step="Dispatched to Local Agent",
            progress_pct=5,
            log_entry={
                "timestamp": datetime.now(UTC).isoformat(),
                "status": "agent_connected",
                "step": "Dispatched to Local Agent",
                "message": f"Dispatched approved job to local agent '{selected_agent_id}'.",
            },
        )
    return job


def handle_agent_job_update(
    db: Session,
    agent_id: str,
    message: Mapping[str, Any],
) -> ExecutionJob:
    """Persist a redacted ``job_update`` event after verifying agent ownership."""
    raw_job_id = str(message.get("job_id") or "").strip()
    if not raw_job_id:
        raise BadRequestError("job_update message is missing job_id.")

    job = repositories.get_job(db, raw_job_id)

    # Prevent one authenticated agent from spoofing or claiming unassigned/other jobs.
    if job.agent_id is None or job.agent_id != agent_id:
        logger.warning(
            "Rejected job_update for job_id=%s from agent_id=%s (owned by %s).",
            job.id,
            agent_id,
            job.agent_id,
        )
        raise ConflictError("Agent is not authorized to update this execution job.")

    # Never overwrite a terminal job state (e.g. cancelled/failed -> completed).
    if job.status in TERMINAL_STATUSES:
        logger.info(
            "Ignoring late job_update for terminal job_id=%s (status=%s, incoming=%s).",
            job.id,
            job.status,
            message.get("status"),
        )
        return job

    incoming_status = str(message.get("status") or "").strip()
    if incoming_status not in ALLOWED_AGENT_UPDATE_STATUSES:
        raise BadRequestError(f"Unsupported execution job status '{incoming_status}'.")

    raw_step = message.get("step") or message.get("stage") or ""
    safe_step = redact_text(str(raw_step).strip()) if raw_step else ""
    safe_message = redact_text(str(message.get("message") or "").strip())
    raw_error = message.get("error")
    safe_error = redact_text(str(raw_error).strip()) if raw_error else ""
    progress_pct = _parse_progress(message.get("progress"))
    timestamp_iso = str(message.get("timestamp") or datetime.now(UTC).isoformat())

    result_patch: dict[str, Any] = {}
    for key in (
        "installation_result",
        "config_status",
        "installed_version",
        "installation_method",
        "target",
        "install_path",
        "config_path",
        "backup_path",
        "requires_user_action",
        "user_action_reasons",
        "rollback_message",
        "details",
    ):
        if key in message and message[key] is not None:
            result_patch[key] = redact_payload(message[key])

    nested_result = message.get("result")
    if isinstance(nested_result, Mapping):
        sanitized_nested = redact_payload(nested_result)
        if isinstance(sanitized_nested, dict):
            result_patch.update(sanitized_nested)

    log_entry: dict[str, Any] = {
        "timestamp": timestamp_iso,
        "status": incoming_status,
        "step": safe_step or incoming_status,
        "message": safe_message or safe_error or f"Status transitioned to {incoming_status}.",
    }
    if safe_error:
        log_entry["error"] = safe_error

    now = datetime.now(UTC)
    started_at = now if incoming_status in STARTED_STATUSES and job.started_at is None else None
    completed_at = now if incoming_status in TERMINAL_STATUSES else None

    was_terminal = job.status in TERMINAL_STATUSES
    activity_event_type: str | None = None
    activity_description: str | None = None
    if not was_terminal and incoming_status in {"completed", "succeeded"}:
        activity_event_type = "execution_job_completed"
        activity_description = f"Completed execution job '{job.id}'."
    elif not was_terminal and incoming_status == "failed":
        activity_event_type = "execution_job_failed"
        activity_description = f"Execution job '{job.id}' failed."

    updated = repositories.update_execution_job_progress(
        db,
        job.id,
        status=incoming_status,
        agent_id=agent_id,
        current_step=safe_step or None,
        progress_pct=progress_pct,
        log_entry=log_entry,
        error_message=safe_error if safe_error else None,
        result_patch=result_patch or None,
        started_at=started_at,
        completed_at=completed_at,
        activity_event_type=activity_event_type,
        activity_description=activity_description,
    )

    if (
        incoming_status in {"completed", "succeeded"}
        and updated.project_id is not None
        and updated.server_id is not None
    ):
        installed_version: str | None = None
        raw_ver = updated.result.get("installed_version") if isinstance(updated.result, dict) else None
        if isinstance(raw_ver, str) and raw_ver.strip():
            installed_version = redact_text(raw_ver.strip())
        repositories.mark_installation_and_integration_completed(
            db,
            project_id=updated.project_id,
            server_id=updated.server_id,
            installed_version=installed_version,
        )

    return updated


async def cancel_job(
    db: Session,
    job_id: uuid.UUID | str,
    *,
    hub: AgentHub | None = None,
) -> ExecutionJob:
    """Cancel a non-terminal execution job and notify the connected agent if assigned."""
    job = repositories.get_job(db, job_id)
    if job.status in TERMINAL_STATUSES:
        raise ConflictError(f"Cannot cancel job in terminal status '{job.status}'.")

    target_hub = hub or agent_hub
    if job.agent_id:
        await target_hub.cancel_job(job.agent_id, str(job.id))

    now = datetime.now(UTC)
    return repositories.update_execution_job_progress(
        db,
        job.id,
        status="cancelled",
        current_step="Cancelled by user",
        completed_at=now,
        log_entry={
            "timestamp": now.isoformat(),
            "status": "cancelled",
            "step": "Cancelled by user",
            "message": "Execution job cancelled by user request.",
        },
        activity_event_type="execution_job_cancelled",
        activity_description=f"Cancelled execution job '{job.id}'.",
    )


async def retry_job(
    db: Session,
    job_id: uuid.UUID | str,
    *,
    hub: AgentHub | None = None,
) -> ExecutionJob:
    """Retry a failed or cancelled job if its setup plan remains explicitly approved."""
    job = repositories.get_job(db, job_id)
    if job.status not in {"failed", "cancelled"}:
        raise ConflictError("Only failed or cancelled jobs can be retried.")

    if job.project_id is None or job.setup_plan_id is None:
        raise ConflictError("Cannot retry job because its project or setup plan reference is missing.")

    setup_plan = repositories.get_setup_plan(db, job.setup_plan_id)
    if setup_plan.status != "approved":
        raise ConflictError("Only explicitly approved setup plans can be executed.")

    result_data = job.result if isinstance(job.result, dict) else {}
    target_client = str(result_data.get("target_client") or "claude_desktop").strip() or "claude_desktop"
    overwrite_approved = bool(result_data.get("overwrite_approved", False))

    retry_request = CreateExecutionJobRequest(
        setup_plan_id=job.setup_plan_id,
        agent_id=None,
        target_client=target_client,
        overwrite_approved=overwrite_approved,
    )
    return await create_and_dispatch_job(db, job.project_id, retry_request, hub=hub)


def get_agents_status(
    db: Session,
    *,
    hub: AgentHub | None = None,
) -> AgentsStatusResponse:
    """Merge persisted local_agents rows with live WebSocket connection status."""
    target_hub = hub or agent_hub
    persisted = repositories.list_local_agents(db)
    items: list[LocalAgentRead] = []
    online_count = 0

    for agent in persisted:
        connected = target_hub.is_connected(agent.id)
        if connected:
            effective_status = agent.status if agent.status in {"online", "busy"} else "online"
            online_count += 1
        else:
            effective_status = "offline"

        items.append(
            LocalAgentRead(
                id=agent.id,
                name=agent.name,
                status=effective_status,  # type: ignore[arg-type]
                agent_version=agent.agent_version,
                os_info=agent.os_info,
                capabilities=dict(agent.capabilities or {}),
                last_heartbeat_at=agent.last_heartbeat_at,
                connected_at=agent.connected_at,
                connected=connected,
                created_at=agent.created_at,
                updated_at=agent.updated_at,
            )
        )

    auth_configured = settings.is_local_agent_auth_configured
    auth_error = target_hub.last_auth_error if auth_configured and online_count == 0 else None
    if not auth_configured:
        auth_status = "not_configured"
    elif online_count > 0:
        auth_status = "connected"
    elif auth_error:
        auth_status = "auth_failed"
    else:
        auth_status = "configured"

    return AgentsStatusResponse(
        online_count=online_count,
        auth_configured=auth_configured,
        auth_status=auth_status,
        auth_error=auth_error,
        agents=items,
    )
