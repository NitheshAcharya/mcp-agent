"""Beginner-friendly Guided Setup & Intelligent Automation REST endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.db.session import get_db
from app.schemas.guided_setup import (
    GuidedEnvironmentReadiness,
    GuidedInstallRequest,
    GuidedInstallResponse,
    GuidedPrepareRequest,
    GuidedPrepareResponse,
    GuidedStartRequest,
    GuidedStartResponse,
    GuidedStatusResponse,
)
from app.services import repositories
from app.services.guided_setup_service import GuidedSetupService, get_environment_readiness

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]


def get_guided_setup_service() -> GuidedSetupService:
    return GuidedSetupService()


GuidedServiceDep = Annotated[GuidedSetupService, Depends(get_guided_setup_service)]


@router.get("/readiness", response_model=GuidedEnvironmentReadiness)
def read_environment_readiness(
    db: DbSession,
    _current_user: CurrentUser,
) -> GuidedEnvironmentReadiness:
    """Check AI provider, Local Companion Agent, and runtime availability."""
    return get_environment_readiness(db)


@router.post("/start", response_model=GuidedStartResponse)
def start_guided_setup(
    payload: GuidedStartRequest,
    db: DbSession,
    service: GuidedServiceDep,
    current_user: CurrentUser,
) -> GuidedStartResponse:
    """Understand a natural-language goal, analyze requirements, and recommend MCP servers."""
    return service.start_guided_flow(db, payload, user_id=current_user.id)


@router.post("/prepare", response_model=GuidedPrepareResponse)
async def prepare_guided_setup(
    payload: GuidedPrepareRequest,
    db: DbSession,
    service: GuidedServiceDep,
    current_user: CurrentUser,
) -> GuidedPrepareResponse:
    """Generate defaults, check prerequisites & saved credentials, and explain permissions."""
    repositories.assert_project_owner(db, payload.project_id, current_user.id)
    return await service.prepare_integration(db, payload)


@router.post("/install", response_model=GuidedInstallResponse)
async def install_guided_setup(
    payload: GuidedInstallRequest,
    db: DbSession,
    service: GuidedServiceDep,
    current_user: CurrentUser,
) -> GuidedInstallResponse:
    """Approve setup, store provided credentials in OS keyring, and start installation."""
    repositories.assert_project_owner(db, payload.project_id, current_user.id)
    return await service.approve_and_install(db, payload)


@router.get("/status/{job_id}", response_model=GuidedStatusResponse)
async def get_guided_install_status(
    job_id: uuid.UUID,
    db: DbSession,
    service: GuidedServiceDep,
    current_user: CurrentUser,
    finalize: bool = Query(default=True),
) -> GuidedStatusResponse:
    """Check installation progress and automatically verify + discover tools when complete."""
    job = repositories.get_job(db, job_id)
    repositories.assert_project_owner(db, job.project_id, current_user.id)
    return await service.get_install_status(db, job_id, finalize=finalize)
