"""Phase 6 MCP setup plan endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.db.session import get_db
from app.schemas.setup_plans import (
    PlanDecisionRequest,
    RegenerateSetupPlanRequest,
    SetupPlanRead,
    UpdateSetupPlanRequest,
)
from app.services import repositories
from app.services.setup_plan_service import SetupPlanService, get_setup_plan_service

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]
SetupPlanServiceDep = Annotated[SetupPlanService, Depends(get_setup_plan_service)]


@router.get("/{plan_id}", response_model=SetupPlanRead, status_code=status.HTTP_200_OK)
def get_setup_plan(
    plan_id: uuid.UUID,
    db: DbSession,
    service: SetupPlanServiceDep,
    current_user: CurrentUser,
) -> SetupPlanRead:
    plan = service.get_plan(db, plan_id)
    repositories.assert_project_owner(db, plan.project_id, current_user.id)
    return plan


@router.patch("/{plan_id}", response_model=SetupPlanRead, status_code=status.HTTP_200_OK)
def update_setup_plan(
    plan_id: uuid.UUID,
    payload: UpdateSetupPlanRequest,
    db: DbSession,
    service: SetupPlanServiceDep,
    current_user: CurrentUser,
) -> SetupPlanRead:
    plan = repositories.get_setup_plan(db, plan_id)
    repositories.assert_project_owner(db, plan.project_id, current_user.id)
    return service.edit_plan(db, plan_id, payload)


@router.post(
    "/{plan_id}/regenerate",
    response_model=SetupPlanRead,
    status_code=status.HTTP_200_OK,
)
def regenerate_setup_plan(
    plan_id: uuid.UUID,
    db: DbSession,
    service: SetupPlanServiceDep,
    current_user: CurrentUser,
    payload: RegenerateSetupPlanRequest | None = None,
) -> SetupPlanRead:
    plan = repositories.get_setup_plan(db, plan_id)
    repositories.assert_project_owner(db, plan.project_id, current_user.id)
    request = payload if payload is not None else RegenerateSetupPlanRequest()
    return service.regenerate_plan(db, plan_id, request)


@router.post(
    "/{plan_id}/approve",
    response_model=SetupPlanRead,
    status_code=status.HTTP_200_OK,
)
def approve_setup_plan(
    plan_id: uuid.UUID,
    db: DbSession,
    service: SetupPlanServiceDep,
    current_user: CurrentUser,
    payload: PlanDecisionRequest | None = None,
) -> SetupPlanRead:
    plan = repositories.get_setup_plan(db, plan_id)
    repositories.assert_project_owner(db, plan.project_id, current_user.id)
    request = payload if payload is not None else PlanDecisionRequest()
    return service.approve_plan(db, plan_id, request)


@router.post(
    "/{plan_id}/reject",
    response_model=SetupPlanRead,
    status_code=status.HTTP_200_OK,
)
def reject_setup_plan(
    plan_id: uuid.UUID,
    db: DbSession,
    service: SetupPlanServiceDep,
    current_user: CurrentUser,
    payload: PlanDecisionRequest | None = None,
) -> SetupPlanRead:
    plan = repositories.get_setup_plan(db, plan_id)
    repositories.assert_project_owner(db, plan.project_id, current_user.id)
    request = payload if payload is not None else PlanDecisionRequest()
    return service.reject_plan(db, plan_id, request)
