"""Execution job endpoints (read-only in Phase 3)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.jobs import ExecutionJobRead
from app.services import repositories

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[ExecutionJobRead])
def list_jobs(
    db: DbSession,
    project_id: uuid.UUID | None = None,
    job_status: Annotated[str | None, Query(alias="status")] = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ExecutionJobRead]:
    jobs = repositories.list_jobs(
        db,
        project_id=project_id,
        status=job_status,
        limit=limit,
        offset=offset,
    )
    return [ExecutionJobRead.model_validate(job) for job in jobs]


@router.get("/{job_id}", response_model=ExecutionJobRead)
def get_job(
    job_id: uuid.UUID,
    db: DbSession,
) -> ExecutionJobRead:
    job = repositories.get_job(db, job_id)
    return ExecutionJobRead.model_validate(job)
