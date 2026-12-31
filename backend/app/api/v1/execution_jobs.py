"""Phase 7 execution job inspection, cancellation, and retry endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.db.session import get_db
from app.schemas.jobs import ExecutionJobRead
from app.services import execution_service, repositories

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]


@router.get("/{job_id}", response_model=ExecutionJobRead)
def get_execution_job(
    job_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> ExecutionJobRead:
    job = repositories.get_job(db, job_id)
    repositories.assert_project_owner(db, job.project_id, current_user.id)
    return ExecutionJobRead.model_validate(job)


@router.post("/{job_id}/cancel", response_model=ExecutionJobRead)
async def cancel_execution_job(
    job_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> ExecutionJobRead:
    existing = repositories.get_job(db, job_id)
    repositories.assert_project_owner(db, existing.project_id, current_user.id)
    job = await execution_service.cancel_job(db, job_id)
    return ExecutionJobRead.model_validate(job)


@router.post(
    "/{job_id}/retry",
    response_model=ExecutionJobRead,
    status_code=status.HTTP_201_CREATED,
)
async def retry_execution_job(
    job_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> ExecutionJobRead:
    existing = repositories.get_job(db, job_id)
    repositories.assert_project_owner(db, existing.project_id, current_user.id)
    job = await execution_service.retry_job(db, job_id)
    return ExecutionJobRead.model_validate(job)
