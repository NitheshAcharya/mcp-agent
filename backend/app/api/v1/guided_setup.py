"""Beginner-friendly Guided Setup & Intelligent Automation REST endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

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
from app.services.guided_setup_service import GuidedSetupService, get_environment_readiness

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]


def get_guided_setup_service() -> GuidedSetupService:
    return GuidedSetupService()


GuidedServiceDep = Annotated[GuidedSetupService, Depends(get_guided_setup_service)]


@router.get("/readiness", response_model=GuidedEnvironmentReadiness)
def read_environment_readiness(db: DbSession) -> GuidedEnvironmentReadiness:
    """Check AI provider, Local Companion Agent, and runtime availability."""
    return get_environment_readiness(db)


@router.post("/start", response_model=GuidedStartResponse)
def start_guided_setup(
    payload: GuidedStartRequest,
    db: DbSession,
    service: GuidedServiceDep,
) -> GuidedStartResponse:
    """Understand a natural-language goal, analyze requirements, and recommend MCP servers."""
    return service.start_guided_flow(db, payload)


@router.post("/prepare", response_model=GuidedPrepareResponse)
async def prepare_guided_setup(
    payload: GuidedPrepareRequest,
    db: DbSession,
    service: GuidedServiceDep,
) -> GuidedPrepareResponse:
    """Generate defaults, check prerequisites & saved credentials, and explain permissions."""
    return await service.prepare_integration(db, payload)


@router.post("/install", response_model=GuidedInstallResponse)
async def install_guided_setup(
    payload: GuidedInstallRequest,
    db: DbSession,
    service: GuidedServiceDep,
) -> GuidedInstallResponse:
    """Approve setup, store provided credentials in OS keyring, and start installation."""
    return await service.approve_and_install(db, payload)


@router.get("/status/{job_id}", response_model=GuidedStatusResponse)
async def get_guided_install_status(
    job_id: uuid.UUID,
    db: DbSession,
    service: GuidedServiceDep,
    finalize: bool = Query(default=True),
) -> GuidedStatusResponse:
    """Check installation progress and automatically verify + discover tools when complete."""
    return await service.get_install_status(db, job_id, finalize=finalize)
