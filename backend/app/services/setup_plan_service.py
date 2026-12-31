"""Service orchestrating Phase 6 MCP setup plan generation, editing, and approval."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from app.db.session import Session

from app.core.errors import AppError, ConflictError
from app.models.entities import MCPServer
from app.modules.setup_planning.planner import SetupPlanBuilder
from app.modules.setup_planning.schemas import ApprovalHistoryEntry
from app.modules.setup_planning.security import SecretValueRejectedError
from app.schemas.setup_plans import (
    GenerateSetupPlansRequest,
    PlanDecisionRequest,
    RegenerateSetupPlanRequest,
    SetupPlanRead,
    UpdateSetupPlanRequest,
)
from app.services import repositories


def _utcnow_iso() -> str:
    return datetime.now(UTC).isoformat()


def _server_to_meta(server: MCPServer) -> dict[str, Any]:
    return {
        "id": str(server.id),
        "name": server.name,
        "title": server.title,
        "description": server.description,
        "package_name": server.package_name,
        "runtime": server.runtime,
        "transport": server.transport,
        "source_url": server.source_url,
        "repository_url": server.repository_url,
        "documentation_url": server.documentation_url,
        "version": server.version,
        "category": server.category,
        "capabilities": list(server.capabilities or []),
        "verified_status": server.verified_status,
        "registry_identifier": server.registry_identifier,
        "registry_source": server.registry_source,
        "install_metadata": (
            dict(server.install_metadata) if isinstance(server.install_metadata, dict) else {}
        ),
    }


def _raise_secret_rejected(exc: SecretValueRejectedError) -> None:
    raise AppError(
        str(exc),
        code="secret_value_rejected",
        status_code=400,
    ) from None


def _build_history_entry(
    *,
    action: str,
    status: str,
    notes: str = "",
) -> dict[str, Any]:
    return ApprovalHistoryEntry(
        action=action,  # type: ignore[arg-type]
        timestamp=_utcnow_iso(),
        status=status,  # type: ignore[arg-type]
        notes=notes,
    ).model_dump()


class SetupPlanService:
    """Coordinates read-only MCP setup planning, non-secret edits, and approval state."""

    def __init__(self, planner: SetupPlanBuilder | None = None) -> None:
        self._planner = planner or SetupPlanBuilder()

    def generate_plans(
        self,
        db: Session,
        project_id: uuid.UUID | str,
        request: GenerateSetupPlansRequest,
    ) -> list[SetupPlanRead]:
        """Generate and persist setup plans for the requested MCP servers."""
        project = repositories.get_project(db, project_id)
        analyses = repositories.list_project_analyses(db, project.id, limit=1, offset=0)
        latest_analysis = analyses[0] if analyses else None
        analysis_id = latest_analysis.id if latest_analysis is not None else None
        analysis_dict = (
            dict(latest_analysis.analysis)
            if latest_analysis is not None and isinstance(latest_analysis.analysis, dict)
            else None
        )

        # Validate that every requested server exists before persisting any plan.
        servers = [repositories.get_mcp_server(db, sid) for sid in request.server_ids]

        results: list[SetupPlanRead] = []
        for server in servers:
            raw_user_config = request.user_configs.get(str(server.id))
            try:
                built = self._planner.build_plan(
                    _server_to_meta(server),
                    analysis=analysis_dict,
                    user_config=raw_user_config,
                )
            except SecretValueRejectedError as exc:
                _raise_secret_rejected(exc)

            persisted_user_config = dict(
                built.plan_data.proposed_config.get("non_secret_config") or {}
            )
            history_entry = _build_history_entry(
                action="created",
                status=built.status,
                notes="Generated Phase 6 setup plan.",
            )
            plan = repositories.upsert_setup_plan(
                db,
                project_id=project.id,
                server_id=server.id,
                analysis_id=analysis_id,
                status=built.status,
                setup_complexity=built.setup_complexity,
                installation_method=built.installation_method,
                plan_data=built.plan_data.model_dump(),
                user_config=persisted_user_config,
                history_entry=history_entry,
            )
            results.append(SetupPlanRead.model_validate(plan))

        return results

    def list_plans(
        self,
        db: Session,
        project_id: uuid.UUID | str,
        status: str | None = None,
    ) -> list[SetupPlanRead]:
        """List setup plans for a project with optional status filtering."""
        plans = repositories.list_setup_plans_for_project(db, project_id, status=status)
        return [SetupPlanRead.model_validate(plan) for plan in plans]

    def get_plan(
        self,
        db: Session,
        plan_id: uuid.UUID | str,
    ) -> SetupPlanRead:
        """Return a single setup plan by ID."""
        plan = repositories.get_setup_plan(db, plan_id)
        return SetupPlanRead.model_validate(plan)

    def edit_plan(
        self,
        db: Session,
        plan_id: uuid.UUID | str,
        request: UpdateSetupPlanRequest,
    ) -> SetupPlanRead:
        """Apply validated non-secret user configuration edits and invalidate prior approval."""
        existing = repositories.get_setup_plan(db, plan_id)
        try:
            updated_plan_data, new_status = self._planner.apply_user_config_edit(
                existing.plan_data,
                request.user_config,
            )
        except SecretValueRejectedError as exc:
            _raise_secret_rejected(exc)

        persisted_user_config = dict(
            updated_plan_data.proposed_config.get("non_secret_config") or {}
        )
        history_entry = _build_history_entry(
            action="edited",
            status=new_status,
            notes=request.notes,
        )
        saved = repositories.save_setup_plan_edit(
            db,
            existing.id,
            plan_data=updated_plan_data.model_dump(),
            user_config=persisted_user_config,
            status=new_status,
            setup_complexity=updated_plan_data.setup_complexity,
            history_entry=history_entry,
        )
        return SetupPlanRead.model_validate(saved)

    def regenerate_plan(
        self,
        db: Session,
        plan_id: uuid.UUID | str,
        request: RegenerateSetupPlanRequest,
    ) -> SetupPlanRead:
        """Rebuild a setup plan from current server metadata and latest analysis."""
        existing = repositories.get_setup_plan(db, plan_id)
        analyses = repositories.list_project_analyses(db, existing.project_id, limit=1, offset=0)
        latest_analysis = analyses[0] if analyses else None
        analysis_id = latest_analysis.id if latest_analysis is not None else None
        analysis_dict = (
            dict(latest_analysis.analysis)
            if latest_analysis is not None and isinstance(latest_analysis.analysis, dict)
            else None
        )

        effective_user_config = (
            request.user_config
            if request.user_config is not None
            else (dict(existing.user_config) if isinstance(existing.user_config, dict) else {})
        )
        try:
            built = self._planner.build_plan(
                _server_to_meta(existing.server),
                analysis=analysis_dict,
                user_config=effective_user_config,
            )
        except SecretValueRejectedError as exc:
            _raise_secret_rejected(exc)

        persisted_user_config = dict(
            built.plan_data.proposed_config.get("non_secret_config") or {}
        )
        history_entry = _build_history_entry(
            action="regenerated",
            status=built.status,
            notes="Regenerated setup plan from current server metadata.",
        )
        saved = repositories.upsert_setup_plan(
            db,
            project_id=existing.project_id,
            server_id=existing.server_id,
            analysis_id=analysis_id,
            status=built.status,
            setup_complexity=built.setup_complexity,
            installation_method=built.installation_method,
            plan_data=built.plan_data.model_dump(),
            user_config=persisted_user_config,
            history_entry=history_entry,
        )
        return SetupPlanRead.model_validate(saved)

    def approve_plan(
        self,
        db: Session,
        plan_id: uuid.UUID | str,
        request: PlanDecisionRequest,
    ) -> SetupPlanRead:
        """Record human approval for a complete setup plan. Never installs or executes."""
        existing = repositories.get_setup_plan(db, plan_id)
        if existing.status == "needs_information":
            raise ConflictError(
                "Cannot approve a setup plan while required information is missing. "
                "Complete or regenerate the plan first."
            )

        history_entry = _build_history_entry(
            action="approved",
            status="approved",
            notes=request.notes,
        )
        saved = repositories.record_setup_plan_decision(
            db,
            existing.id,
            status="approved",
            notes=request.notes,
            history_entry=history_entry,
        )
        return SetupPlanRead.model_validate(saved)

    def reject_plan(
        self,
        db: Session,
        plan_id: uuid.UUID | str,
        request: PlanDecisionRequest,
    ) -> SetupPlanRead:
        """Record human rejection for a setup plan."""
        existing = repositories.get_setup_plan(db, plan_id)
        history_entry = _build_history_entry(
            action="rejected",
            status="rejected",
            notes=request.notes,
        )
        saved = repositories.record_setup_plan_decision(
            db,
            existing.id,
            status="rejected",
            notes=request.notes,
            history_entry=history_entry,
        )
        return SetupPlanRead.model_validate(saved)


def get_setup_plan_service() -> SetupPlanService:
    """FastAPI dependency returning a :class:`SetupPlanService` instance."""
    return SetupPlanService()


__all__ = ["SetupPlanService", "get_setup_plan_service"]
