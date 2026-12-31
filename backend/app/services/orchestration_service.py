"""Phase 9 AI task orchestration service with approval gating, rate limiting, and cancellation."""

from __future__ import annotations

import asyncio
import logging
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from app.db.session import Session

from app.ai.providers import AIProvider, get_provider
from app.core.errors import AppError, ConflictError
from app.models.entities import AgentTaskRun, AgentTaskStep
from app.orchestration.permissions import compute_approval_hash
from app.orchestration.planner import TaskPlanner
from app.orchestration.result_processor import summarize_results
from app.orchestration.schemas import (
    OrchestrationPlan,
    OrchestrationStepPlan,
    TaskRunRead,
    TaskStepRead,
    TaskSubmissionRequest,
)
from app.orchestration.tool_selector import (
    filter_eligible_tools,
    resolve_step_arguments,
    validate_tool_arguments,
)
from app.services import repositories
from app.services.agent_hub import AgentHub, agent_hub
from app.services.execution_service import redact_payload, redact_text
from app.services.mcp_runtime_service import _build_rpc_server_context

logger = logging.getLogger(__name__)

_STEP_REF_RE = re.compile(r"\$step\.(\d+)(\.[A-Za-z0-9_.-]+)?")


def _shift_step_refs(value: Any, offset: int) -> Any:
    if offset == 0:
        return value
    if isinstance(value, str):
        return _STEP_REF_RE.sub(
            lambda m: f"$step.{int(m.group(1)) + offset}{m.group(2) or ''}",
            value,
        )
    if isinstance(value, Mapping):
        return {str(k): _shift_step_refs(v, offset) for k, v in value.items()}
    if isinstance(value, list):
        return [_shift_step_refs(item, offset) for item in value]
    return value


def _normalize_step_indices(plan: OrchestrationPlan) -> list[OrchestrationStepPlan]:
    if not plan.steps:
        return []
    min_index = min(step.step_index for step in plan.steps)
    offset = 1 - min_index if min_index < 1 else 0
    if offset == 0:
        return list(plan.steps)
    normalized: list[OrchestrationStepPlan] = []
    for step in plan.steps:
        normalized.append(
            step.model_copy(
                update={
                    "step_index": step.step_index + offset,
                    "depends_on": [dep + offset for dep in step.depends_on],
                    "arguments": _shift_step_refs(step.arguments, offset),
                }
            )
        )
    return normalized


def _step_to_hash_dict(step: AgentTaskStep) -> dict[str, Any]:
    return {
        "step_index": step.step_index,
        "server_id": str(step.server_id) if step.server_id is not None else "",
        "tool_name": step.tool_name,
        "arguments": dict(step.arguments or {}),
    }


def _to_task_step_read(
    step: AgentTaskStep,
    *,
    server_name_fallback: str = "",
) -> TaskStepRead:
    server_name = step.server.name if step.server is not None else server_name_fallback
    output: dict[str, Any] | None = None
    if step.output_data:
        output = dict(step.output_data)
        if step.raw_text_output and "raw_text_output" not in output:
            output["raw_text_output"] = step.raw_text_output
    elif step.raw_text_output:
        output = {"text": step.raw_text_output}

    return TaskStepRead(
        id=step.id,
        task_run_id=step.run_id,
        step_index=step.step_index,
        title=step.title,
        step_type=step.step_type,
        server_id=step.server_id,
        server_name=server_name,
        tool_name=step.tool_name,
        arguments=dict(step.arguments or {}),
        depends_on=list(step.depends_on or []),
        operation_category=step.operation_category,  # type: ignore[arg-type]
        requires_approval=bool(step.requires_approval),
        approval_status=step.approval_status,  # type: ignore[arg-type]
        status=step.status,  # type: ignore[arg-type]
        selection_reason=step.selection_reason,
        expected_effect=step.expected_effect,
        output=output,
        error_message=step.error_message or None,
        started_at=step.started_at,
        completed_at=step.completed_at,
        created_at=step.created_at,
    )


def _to_task_run_read(run: AgentTaskRun) -> TaskRunRead:
    plan_meta = run.execution_plan if isinstance(run.execution_plan, dict) else {}
    required_capabilities = [
        str(item) for item in plan_meta.get("required_capabilities", []) if str(item).strip()
    ]
    missing_capabilities = [
        str(item) for item in plan_meta.get("missing_capabilities", []) if str(item).strip()
    ]

    step_name_fallbacks: dict[int, str] = {}
    for raw_step in plan_meta.get("steps", []):
        if isinstance(raw_step, Mapping) and "step_index" in raw_step:
            try:
                step_name_fallbacks[int(raw_step["step_index"])] = str(
                    raw_step.get("server_name") or ""
                )
            except (TypeError, ValueError):
                continue

    sorted_steps = sorted(run.steps, key=lambda s: s.step_index)
    step_reads = [
        _to_task_step_read(
            step,
            server_name_fallback=step_name_fallbacks.get(step.step_index, ""),
        )
        for step in sorted_steps
    ]

    computed_hash = (
        compute_approval_hash([_step_to_hash_dict(s) for s in sorted_steps])
        if sorted_steps
        else None
    )
    approval_hash = run.approved_snapshot_hash or computed_hash

    return TaskRunRead(
        id=run.id,
        project_id=run.project_id,
        user_task=run.user_task,
        provider=run.provider or None,
        model=run.model_name or None,
        status=run.status,  # type: ignore[arg-type]
        approval_status=run.approval_status,  # type: ignore[arg-type]
        approval_hash=approval_hash,
        plan_summary=run.plan_summary,
        required_capabilities=required_capabilities,
        missing_capabilities=missing_capabilities,
        result_summary=run.final_summary or None,
        error_message=run.error_message or None,
        steps=step_reads,
        created_at=run.created_at,
        updated_at=run.updated_at,
        completed_at=run.completed_at,
    )


def _extract_step_output(response: Mapping[str, Any]) -> tuple[dict[str, Any], str]:
    raw_output = response.get("output")
    if raw_output is None:
        raw_output = response.get("structured_content")
    if raw_output is None:
        raw_output = response.get("result")

    output_dict: dict[str, Any]
    if isinstance(raw_output, Mapping):
        output_dict = dict(raw_output)
    elif raw_output is not None:
        output_dict = {"result": raw_output}
    else:
        output_dict = {}

    raw_text = str(
        response.get("raw_text_output")
        or response.get("text_output")
        or response.get("text")
        or ""
    ).strip()

    safe_output = redact_payload(output_dict)
    if not isinstance(safe_output, dict):
        safe_output = {"result": safe_output}
    safe_text = redact_text(raw_text)[:8000]
    return safe_output, safe_text


class OrchestrationService:
    """Coordinates AI task planning, human approval gating, and MCP tool execution."""

    def __init__(self, *, max_runs_per_minute: int = 10) -> None:
        self.max_runs_per_minute = max_runs_per_minute
        self._rate_limit_buckets: dict[uuid.UUID, deque[float]] = defaultdict(deque)
        self._rate_limit_lock = threading.Lock()
        self._cancel_events: dict[uuid.UUID, asyncio.Event] = {}

    def _enforce_rate_limit(self, project_id: uuid.UUID) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._rate_limit_lock:
            bucket = self._rate_limit_buckets[project_id]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_runs_per_minute:
                raise AppError(
                    "Rate limit exceeded for orchestration execution. Please wait before retrying.",
                    code="rate_limit_exceeded",
                    status_code=429,
                )
            bucket.append(now)

    def get_run(self, db: Session, run_id: uuid.UUID | str) -> TaskRunRead:
        run = repositories.get_agent_task_run(db, run_id)
        return _to_task_run_read(run)

    def list_runs(
        self,
        db: Session,
        project_id: uuid.UUID | str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[TaskRunRead]:
        repositories.get_project(db, project_id)
        runs = repositories.list_agent_task_runs(db, project_id, limit=limit, offset=offset)
        return [_to_task_run_read(run) for run in runs]

    def submit_and_plan(
        self,
        db: Session,
        project_id: uuid.UUID | str,
        request: TaskSubmissionRequest,
        *,
        provider: AIProvider | None = None,
    ) -> TaskRunRead:
        project = repositories.get_project(db, project_id)
        all_tools = repositories.list_discovered_tools_for_project(db, project.id)
        available_tools, _warnings = filter_eligible_tools(all_tools)
        available_keys = {(t.server_id, t.tool_name) for t in available_tools}
        unavailable_tools = [
            t for t in all_tools if (t.server_id, t.tool_name) not in available_keys
        ]

        if not available_tools:
            run = repositories.create_agent_task_run(
                db,
                project_id=project.id,
                user_task=request.task,
                status="failed",
                provider=request.provider or "",
                model_name=request.model or "",
                plan_summary=(
                    "No connected and enabled MCP tools are available for this project."
                ),
                execution_plan={
                    "required_capabilities": [],
                    "missing_capabilities": ["connected_mcp_tools"],
                    "steps": [],
                },
                approval_status="not_required",
                error_message=(
                    "No eligible MCP tools are connected and enabled for this project."
                ),
                steps=(),
                activity_event=(
                    "agent_task_planned",
                    "AI task planning failed: no connected and enabled MCP tools.",
                    {"eligible_tools_count": 0, "status": "failed"},
                ),
            )
            return _to_task_run_read(run)

        ai_provider = provider if provider is not None else get_provider(request.provider)
        plan, used_provider, used_model = TaskPlanner().plan(
            request.task,
            available_tools,
            unavailable_tools,
            ai_provider,
            model=request.model,
        )

        normalized_steps = _normalize_step_indices(plan)
        needs_approval = any(
            step.step_type == "tool_call" and step.requires_approval
            for step in normalized_steps
        )
        run_approval_status = "pending" if needs_approval else "not_required"
        run_status = "awaiting_approval" if needs_approval else "pending"

        step_rows: list[dict[str, Any]] = []
        for step in normalized_steps:
            step_needs_approval = step.step_type == "tool_call" and step.requires_approval
            step_rows.append(
                {
                    "step_index": step.step_index,
                    "title": step.title,
                    "step_type": step.step_type,
                    "server_id": step.server_id,
                    "server_name": step.server_name,
                    "tool_name": step.tool_name,
                    "arguments": dict(step.arguments),
                    "depends_on": list(step.depends_on),
                    "operation_category": step.operation_category,
                    "requires_approval": step.requires_approval,
                    "approval_status": "pending" if step_needs_approval else "not_required",
                    "selection_reason": step.selection_reason,
                    "expected_effect": step.expected_effect,
                    "status": "awaiting_approval" if step_needs_approval else "pending",
                }
            )

        execution_plan_payload = {
            "plan_summary": plan.plan_summary,
            "required_capabilities": list(plan.required_capabilities),
            "missing_capabilities": list(plan.missing_capabilities),
            "steps": [step.model_dump() for step in normalized_steps],
        }

        run = repositories.create_agent_task_run(
            db,
            project_id=project.id,
            user_task=request.task,
            status=run_status,
            provider=used_provider,
            model_name=used_model,
            plan_summary=plan.plan_summary,
            execution_plan=execution_plan_payload,
            approval_status=run_approval_status,
            steps=step_rows,
            activity_event=(
                "agent_task_planned",
                f"Planned AI task with {len(step_rows)} step(s) (status={run_status}).",
                {
                    "steps_count": len(step_rows),
                    "requires_approval": needs_approval,
                    "provider": used_provider,
                    "model_name": used_model,
                },
            ),
        )
        return _to_task_run_read(run)

    def approve_run(
        self,
        db: Session,
        run_id: uuid.UUID | str,
        *,
        notes: str = "",
        approval_hash: str | None = None,
    ) -> TaskRunRead:
        run = repositories.get_agent_task_run(db, run_id)
        if run.status in ("completed", "cancelled", "running"):
            raise ConflictError(
                f"Cannot approve task run in '{run.status}' status."
            )

        sorted_steps = sorted(run.steps, key=lambda s: s.step_index)
        current_hash = compute_approval_hash([_step_to_hash_dict(s) for s in sorted_steps])
        if approval_hash is not None and approval_hash != current_hash:
            raise ConflictError(
                "Approval hash does not match the current task plan."
            )

        now = datetime.now(UTC)
        for step in sorted_steps:
            if step.requires_approval or step.status == "awaiting_approval":
                repositories.update_agent_task_step(
                    db,
                    step.id,
                    approval_status="approved",
                    status="pending",
                )

        updated = repositories.update_agent_task_run(
            db,
            run.id,
            approval_status="approved",
            approved_snapshot_hash=current_hash,
            approval_notes=redact_text(notes.strip())[:1000],
            approved_at=now,
            status="pending" if run.status == "awaiting_approval" else run.status,
        )
        repositories.record_project_activity(
            db,
            project_id=updated.project_id,
            event_type="agent_task_approved",
            description="Approved AI task orchestration plan.",
            metadata={"run_id": str(updated.id), "approval_hash": current_hash},
        )
        return _to_task_run_read(updated)

    def reject_run(
        self,
        db: Session,
        run_id: uuid.UUID | str,
        *,
        notes: str = "",
    ) -> TaskRunRead:
        run = repositories.get_agent_task_run(db, run_id)
        if run.status in ("completed", "running"):
            raise ConflictError(
                f"Cannot reject task run in '{run.status}' status."
            )

        now = datetime.now(UTC)
        for step in run.steps:
            if step.status in ("pending", "awaiting_approval"):
                repositories.update_agent_task_step(
                    db,
                    step.id,
                    approval_status="rejected" if step.requires_approval else step.approval_status,
                    status="cancelled",
                    completed_at=now,
                )

        updated = repositories.update_agent_task_run(
            db,
            run.id,
            approval_status="rejected",
            status="cancelled",
            approval_notes=redact_text(notes.strip())[:1000],
            rejected_at=now,
            completed_at=now,
        )
        repositories.record_project_activity(
            db,
            project_id=updated.project_id,
            event_type="agent_task_rejected",
            description="Rejected AI task orchestration plan.",
            metadata={"run_id": str(updated.id)},
        )
        return _to_task_run_read(updated)

    async def execute_run(
        self,
        db: Session,
        run_id: uuid.UUID | str,
        *,
        hub: AgentHub | None = None,
        provider: AIProvider | None = None,
    ) -> TaskRunRead:
        run = repositories.get_agent_task_run(db, run_id)
        self._enforce_rate_limit(run.project_id)

        if run.approval_status == "rejected":
            raise ConflictError("Rejected task runs cannot be executed.")
        if run.status in ("cancelled", "completed", "running"):
            raise ConflictError(f"Task run cannot be executed in '{run.status}' status.")

        sorted_steps = sorted(run.steps, key=lambda s: s.step_index)
        requires_any_approval = any(step.requires_approval for step in sorted_steps)
        if requires_any_approval:
            expected_hash = compute_approval_hash([_step_to_hash_dict(s) for s in sorted_steps])
            if (
                run.approval_status != "approved"
                or not run.approved_snapshot_hash
                or run.approved_snapshot_hash != expected_hash
            ):
                raise ConflictError(
                    "Task run requires valid human approval matching the current plan."
                )

        pending_tool_steps = [
            step
            for step in sorted_steps
            if step.step_type == "tool_call" and step.status != "completed"
        ]
        target_hub = hub or agent_hub
        selected_agent_id: str | None = None
        if pending_tool_steps:
            selected_agent_id = target_hub.select_agent()
            if selected_agent_id is None:
                raise AppError(
                    "No local agent is currently connected.",
                    code="agent_offline",
                    status_code=503,
                )

        cancel_event = asyncio.Event()
        self._cancel_events[run.id] = cancel_event
        now = datetime.now(UTC)
        repositories.update_agent_task_run(
            db,
            run.id,
            status="running",
            started_at=run.started_at or now,
            error_message="",
        )

        step_outputs: dict[int, dict[str, Any]] = {}
        step_results: list[dict[str, Any]] = []

        try:
            for step in sorted_steps:
                if step.status == "completed":
                    step_outputs[step.step_index] = dict(step.output_data or {})
                    step_results.append(
                        {
                            "step_index": step.step_index,
                            "title": step.title,
                            "tool_name": step.tool_name,
                            "status": "completed",
                            "output": dict(step.output_data or {}),
                        }
                    )
                    continue

                if cancel_event.is_set():
                    cancel_time = datetime.now(UTC)
                    for rem in sorted_steps:
                        if rem.status in ("pending", "awaiting_approval", "running"):
                            repositories.update_agent_task_step(
                                db, rem.id, status="cancelled", completed_at=cancel_time
                            )
                    cancelled_run = repositories.update_agent_task_run(
                        db,
                        run.id,
                        status="cancelled",
                        completed_at=cancel_time,
                    )
                    repositories.record_project_activity(
                        db,
                        project_id=run.project_id,
                        event_type="agent_task_cancelled",
                        description="AI task execution was cancelled.",
                        metadata={"run_id": str(run.id)},
                    )
                    return _to_task_run_read(cancelled_run)

                repositories.update_agent_task_run(
                    db, run.id, current_step_index=step.step_index
                )

                if step.step_type == "noop":
                    step_now = datetime.now(UTC)
                    repositories.update_agent_task_step(
                        db,
                        step.id,
                        status="completed",
                        started_at=step_now,
                        completed_at=step_now,
                    )
                    step_outputs[step.step_index] = {}
                    step_results.append(
                        {
                            "step_index": step.step_index,
                            "title": step.title,
                            "status": "completed",
                        }
                    )
                    continue

                if step.step_type == "summarize":
                    step_now = datetime.now(UTC)
                    repositories.update_agent_task_step(
                        db,
                        step.id,
                        status="completed",
                        started_at=step_now,
                        completed_at=step_now,
                    )
                    continue

                # step_type == "tool_call"
                step_started = datetime.now(UTC)
                repositories.update_agent_task_step(
                    db, step.id, status="running", started_at=step_started, error_message=""
                )

                try:
                    resolved_args = resolve_step_arguments(
                        dict(step.arguments or {}), step_outputs
                    )
                    input_schema = repositories.get_mcp_tool_schema(
                        db, step.server_id, step.tool_name
                    )
                    is_valid, arg_errors = validate_tool_arguments(
                        resolved_args, input_schema, strict=True
                    )
                    if not is_valid:
                        raise ValueError("; ".join(arg_errors))

                    server = step.server
                    if server is None and step.server_id is not None:
                        server = repositories.get_mcp_server(db, step.server_id)
                    if server is None:
                        raise ValueError(
                            f"MCP server for step {step.step_index} is no longer available."
                        )

                    setup_plan = repositories.get_latest_setup_plan_for_server(
                        db, server.id, project_id=run.project_id
                    )
                    rpc_payload = _build_rpc_server_context(
                        server, setup_plan, target_client="vscode"
                    )
                    rpc_payload.update(
                        {
                            "run_id": str(run.id),
                            "step_index": step.step_index,
                            "tool_name": step.tool_name,
                            "arguments": resolved_args,
                            "approval_verified": True,
                        }
                    )

                    assert selected_agent_id is not None
                    response = await target_hub.request_agent(
                        selected_agent_id,
                        "mcp_call_tool",
                        rpc_payload,
                        timeout=35.0,
                    )

                    safe_output, safe_text = _extract_step_output(response)
                    raw_err = str(
                        response.get("error_message") or response.get("error") or ""
                    ).strip()
                    is_error = bool(response.get("is_error", False)) or (
                        response.get("success") is False
                    )

                    if is_error or raw_err:
                        safe_err = redact_text(
                            raw_err or f"Tool '{step.tool_name}' returned an error."
                        )[:1000]
                        fail_time = datetime.now(UTC)
                        repositories.update_agent_task_step(
                            db,
                            step.id,
                            status="failed",
                            output_data=safe_output,
                            raw_text_output=safe_text,
                            error_message=safe_err,
                            completed_at=fail_time,
                        )
                        failed_run = repositories.update_agent_task_run(
                            db,
                            run.id,
                            status="failed",
                            error_message=safe_err,
                            completed_at=fail_time,
                        )
                        repositories.record_project_activity(
                            db,
                            project_id=run.project_id,
                            event_type="agent_task_failed",
                            description=f"AI task failed at step {step.step_index}.",
                            metadata={
                                "run_id": str(run.id),
                                "step_index": step.step_index,
                                "error_message": safe_err,
                            },
                        )
                        return _to_task_run_read(failed_run)

                    done_time = datetime.now(UTC)
                    repositories.update_agent_task_step(
                        db,
                        step.id,
                        status="completed",
                        output_data=safe_output,
                        raw_text_output=safe_text,
                        completed_at=done_time,
                    )
                    step_outputs[step.step_index] = safe_output
                    step_results.append(
                        {
                            "step_index": step.step_index,
                            "title": step.title,
                            "tool_name": step.tool_name,
                            "status": "completed",
                            "output": safe_output,
                        }
                    )

                except (AppError, ValueError, TypeError) as exc:
                    err_text = exc.message if isinstance(exc, AppError) else str(exc)
                    safe_err = redact_text(err_text)[:1000]
                    fail_time = datetime.now(UTC)
                    repositories.update_agent_task_step(
                        db,
                        step.id,
                        status="failed",
                        error_message=safe_err,
                        completed_at=fail_time,
                    )
                    failed_run = repositories.update_agent_task_run(
                        db,
                        run.id,
                        status="failed",
                        error_message=safe_err,
                        completed_at=fail_time,
                    )
                    repositories.record_project_activity(
                        db,
                        project_id=run.project_id,
                        event_type="agent_task_failed",
                        description=f"AI task failed at step {step.step_index}.",
                        metadata={
                            "run_id": str(run.id),
                            "step_index": step.step_index,
                            "error_message": safe_err,
                        },
                    )
                    return _to_task_run_read(failed_run)

            summary_provider = provider
            if summary_provider is None and run.provider:
                try:
                    summary_provider = get_provider(run.provider)
                except AppError:
                    summary_provider = None

            final_summary = summarize_results(
                run.user_task,
                step_results,
                provider=summary_provider,
                model=run.model_name or None,
            )
            completed_time = datetime.now(UTC)
            completed_run = repositories.update_agent_task_run(
                db,
                run.id,
                status="completed",
                final_summary=final_summary,
                completed_at=completed_time,
            )
            repositories.record_project_activity(
                db,
                project_id=run.project_id,
                event_type="agent_task_completed",
                description="Completed AI task orchestration run.",
                metadata={"run_id": str(run.id), "steps_count": len(sorted_steps)},
            )
            return _to_task_run_read(completed_run)
        finally:
            self._cancel_events.pop(run.id, None)

    def cancel_run(self, db: Session, run_id: uuid.UUID | str) -> TaskRunRead:
        run = repositories.get_agent_task_run(db, run_id)
        if run.status == "completed":
            raise ConflictError("Completed task runs cannot be cancelled.")

        event = self._cancel_events.get(run.id)
        if event is not None:
            event.set()

        if run.status == "cancelled":
            return _to_task_run_read(run)

        now = datetime.now(UTC)
        for step in run.steps:
            if step.status in ("pending", "awaiting_approval", "running"):
                repositories.update_agent_task_step(
                    db, step.id, status="cancelled", completed_at=now
                )

        updated = repositories.update_agent_task_run(
            db,
            run.id,
            status="cancelled",
            completed_at=now,
        )
        repositories.record_project_activity(
            db,
            project_id=updated.project_id,
            event_type="agent_task_cancelled",
            description="Cancelled AI task orchestration run.",
            metadata={"run_id": str(updated.id)},
        )
        return _to_task_run_read(updated)

    async def retry_run(
        self,
        db: Session,
        run_id: uuid.UUID | str,
        *,
        hub: AgentHub | None = None,
        provider: AIProvider | None = None,
    ) -> TaskRunRead:
        run = repositories.get_agent_task_run(db, run_id)
        if run.status not in ("failed", "cancelled"):
            raise ConflictError(
                f"Only failed or cancelled task runs can be retried (got '{run.status}')."
            )
        if run.approval_status == "rejected":
            raise ConflictError("Rejected task runs cannot be retried.")

        for step in run.steps:
            if step.status in ("failed", "cancelled"):
                repositories.update_agent_task_step(
                    db,
                    step.id,
                    status="pending",
                    error_message="",
                    completed_at=None,
                )

        repositories.update_agent_task_run(
            db,
            run.id,
            status="pending",
            error_message="",
            completed_at=None,
        )
        return await self.execute_run(db, run.id, hub=hub, provider=provider)


orchestration_service = OrchestrationService()


def get_orchestration_service() -> OrchestrationService:
    """Return the process-wide AI task orchestration service."""
    return orchestration_service
