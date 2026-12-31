"""Project workspace endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.ai.schemas.analysis import ProjectAnalysisRead, ProjectAnalyzeRequest
from app.ai.services.analysis_service import AnalysisService, get_analysis_service
from app.db.session import get_db
from app.schemas.activity_logs import ActivityLogRead
from app.schemas.discovery import (
    DiscoverProjectRequest,
    DiscoveryResultResponse,
    ProjectRecommendationsResponse,
)
from app.schemas.projects import (
    ProjectCreate,
    ProjectRead,
    ProjectStatus,
    ProjectType,
    ProjectUpdate,
)
from app.services import repositories
from app.services.discovery_service import DiscoveryService, get_discovery_service

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]
AnalysisServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]
DiscoveryServiceDep = Annotated[DiscoveryService, Depends(get_discovery_service)]


@router.get("", response_model=list[ProjectRead])
def list_projects(
    db: DbSession,
    project_status: Annotated[ProjectStatus | None, Query(alias="status")] = None,
    project_type: ProjectType | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ProjectRead]:
    projects = repositories.list_projects(
        db,
        status=project_status,
        project_type=project_type,
        limit=limit,
        offset=offset,
    )
    return [ProjectRead.model_validate(project) for project in projects]


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: DbSession,
) -> ProjectRead:
    project = repositories.create_project(db, payload)
    return ProjectRead.model_validate(project)


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: uuid.UUID,
    db: DbSession,
) -> ProjectRead:
    project = repositories.get_project(db, project_id)
    return ProjectRead.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    db: DbSession,
) -> ProjectRead:
    project = repositories.update_project(db, project_id, payload)
    return ProjectRead.model_validate(project)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_project(
    project_id: uuid.UUID,
    db: DbSession,
) -> Response:
    repositories.delete_project(db, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{project_id}/activity", response_model=list[ActivityLogRead])
def list_project_activity(
    project_id: uuid.UUID,
    db: DbSession,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ActivityLogRead]:
    # Verify the project exists so unknown IDs return 404.
    repositories.get_project(db, project_id)
    entries = repositories.list_activity_logs(
        db,
        project_id=project_id,
        limit=limit,
        offset=offset,
    )
    return [ActivityLogRead.model_validate(entry) for entry in entries]


@router.post(
    "/{project_id}/analyze",
    response_model=ProjectAnalysisRead,
    status_code=status.HTTP_201_CREATED,
)
def analyze_project(
    project_id: uuid.UUID,
    payload: ProjectAnalyzeRequest,
    db: DbSession,
    service: AnalysisServiceDep,
) -> ProjectAnalysisRead:
    record = service.analyze_and_persist(db, project_id, payload)
    return ProjectAnalysisRead.model_validate(record)


@router.get("/{project_id}/analyses", response_model=list[ProjectAnalysisRead])
def list_project_analyses(
    project_id: uuid.UUID,
    db: DbSession,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ProjectAnalysisRead]:
    records = repositories.list_project_analyses(
        db,
        project_id=project_id,
        limit=limit,
        offset=offset,
    )
    return [ProjectAnalysisRead.model_validate(record) for record in records]


@router.post(
    "/{project_id}/discover",
    response_model=DiscoveryResultResponse,
    status_code=status.HTTP_200_OK,
)
def discover_project_mcp_servers(
    project_id: uuid.UUID,
    db: DbSession,
    service: DiscoveryServiceDep,
    payload: DiscoverProjectRequest | None = None,
) -> DiscoveryResultResponse:
    request = payload if payload is not None else DiscoverProjectRequest()
    return service.discover_and_recommend(db, project_id, request)


@router.get(
    "/{project_id}/recommendations",
    response_model=ProjectRecommendationsResponse,
    status_code=status.HTTP_200_OK,
)
def get_project_recommendations(
    project_id: uuid.UUID,
    db: DbSession,
    service: DiscoveryServiceDep,
) -> ProjectRecommendationsResponse:
    return service.get_project_recommendations(db, project_id)
