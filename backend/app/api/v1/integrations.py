"""Project integration endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.db.session import get_db
from app.schemas.integrations import (
    ProjectIntegrationRead,
    ProjectIntegrationUpdate,
    ProjectIntegrationUpsert,
)
from app.services import repositories

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]


@router.get("/{project_id}/integrations", response_model=list[ProjectIntegrationRead])
def list_project_integrations(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> list[ProjectIntegrationRead]:
    repositories.assert_project_owner(db, project_id, current_user.id)
    integrations = repositories.list_project_integrations(db, project_id)
    return [ProjectIntegrationRead.model_validate(item) for item in integrations]


@router.put("/{project_id}/integrations/{server_id}", response_model=ProjectIntegrationRead)
def upsert_project_integration(
    project_id: uuid.UUID,
    server_id: uuid.UUID,
    payload: ProjectIntegrationUpsert,
    db: DbSession,
    current_user: CurrentUser,
) -> ProjectIntegrationRead:
    repositories.assert_project_owner(db, project_id, current_user.id)
    integration = repositories.upsert_or_update_project_integration(
        db,
        project_id=project_id,
        server_id=server_id,
        enabled=payload.enabled,
        permissions=payload.permissions,
        configuration_status=payload.configuration_status,
        device_id=payload.device_id,
    )
    return ProjectIntegrationRead.model_validate(integration)


@router.patch(
    "/{project_id}/integrations/{integration_id}",
    response_model=ProjectIntegrationRead,
)
def update_project_integration(
    project_id: uuid.UUID,
    integration_id: uuid.UUID,
    payload: ProjectIntegrationUpdate,
    db: DbSession,
    current_user: CurrentUser,
) -> ProjectIntegrationRead:
    repositories.assert_project_owner(db, project_id, current_user.id)
    integration = repositories.update_project_integration_by_id(
        db,
        project_id=project_id,
        integration_id=integration_id,
        patch=payload,
    )
    return ProjectIntegrationRead.model_validate(integration)
