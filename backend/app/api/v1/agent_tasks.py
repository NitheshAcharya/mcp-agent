"""Phase 9 AI task orchestration inspection, approval, execution, and control endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.db.session import get_db
from app.orchestration.schemas import TaskApprovalRequest, TaskRunRead
from app.services import repositories
from app.services.orchestration_service import OrchestrationService, get_orchestration_service

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]
OrchestrationServiceDep = Annotated[OrchestrationService, Depends(get_orchestration_service)]


@router.get("/{run_id}", response_model=TaskRunRead, status_code=status.HTTP_200_OK)
def get_agent_task_run(
    run_id: uuid.UUID,
    db: DbSession,
    service: OrchestrationServiceDep,
    current_user: CurrentUser,
) -> TaskRunRead:
    run = service.get_run(db, run_id)
    repositories.assert_project_owner(db, run.project_id, current_user.id)
    return run


@router.post("/{run_id}/approve", response_model=TaskRunRead, status_code=status.HTTP_200_OK)
def approve_agent_task_run(
    run_id: uuid.UUID,
    db: DbSession,
    service: OrchestrationServiceDep,
    current_user: CurrentUser,
    payload: TaskApprovalRequest | None = None,
) -> TaskRunRead:
    run = service.get_run(db, run_id)
    repositories.assert_project_owner(db, run.project_id, current_user.id)
    if payload is not None and not payload.approved:
        return service.reject_run(db, run_id, notes=payload.comment or "")
    return service.approve_run(
        db,
        run_id,
        notes=(payload.comment or "") if payload is not None else "",
        approval_hash=payload.approval_hash if payload is not None else None,
    )


@router.post("/{run_id}/reject", response_model=TaskRunRead, status_code=status.HTTP_200_OK)
def reject_agent_task_run(
    run_id: uuid.UUID,
    db: DbSession,
    service: OrchestrationServiceDep,
    current_user: CurrentUser,
    payload: TaskApprovalRequest | None = None,
) -> TaskRunRead:
    run = service.get_run(db, run_id)
    repositories.assert_project_owner(db, run.project_id, current_user.id)
    return service.reject_run(
        db,
        run_id,
        notes=(payload.comment or "") if payload is not None else "",
    )


@router.post("/{run_id}/execute", response_model=TaskRunRead, status_code=status.HTTP_200_OK)
async def execute_agent_task_run(
    run_id: uuid.UUID,
    db: DbSession,
    service: OrchestrationServiceDep,
    current_user: CurrentUser,
) -> TaskRunRead:
    run = service.get_run(db, run_id)
    repositories.assert_project_owner(db, run.project_id, current_user.id)
    return await service.execute_run(db, run_id)


@router.post("/{run_id}/cancel", response_model=TaskRunRead, status_code=status.HTTP_200_OK)
def cancel_agent_task_run(
    run_id: uuid.UUID,
    db: DbSession,
    service: OrchestrationServiceDep,
    current_user: CurrentUser,
) -> TaskRunRead:
    run = service.get_run(db, run_id)
    repositories.assert_project_owner(db, run.project_id, current_user.id)
    return service.cancel_run(db, run_id)


@router.post("/{run_id}/retry", response_model=TaskRunRead, status_code=status.HTTP_200_OK)
async def retry_agent_task_run(
    run_id: uuid.UUID,
    db: DbSession,
    service: OrchestrationServiceDep,
    current_user: CurrentUser,
) -> TaskRunRead:
    run = service.get_run(db, run_id)
    repositories.assert_project_owner(db, run.project_id, current_user.id)
    return await service.retry_run(db, run_id)
