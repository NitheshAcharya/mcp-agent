"""Project workspace endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.ai.schemas.analysis import ProjectAnalysisRead, ProjectAnalyzeRequest
from app.ai.services.analysis_service import AnalysisService, get_analysis_service
from app.core.auth import CurrentUser
from app.db.session import get_db
from app.modules.setup_planning.schemas import SetupPlanStatus
from app.orchestration.schemas import TaskRunRead, TaskSubmissionRequest
from app.schemas.activity_logs import ActivityLogRead
from app.schemas.discovery import (
    DiscoverProjectRequest,
    DiscoveryResultResponse,
    ProjectRecommendationsResponse,
)
from app.schemas.execution import CreateExecutionJobRequest
from app.schemas.jobs import ExecutionJobRead
from app.schemas.projects import (
    ProjectCreate,
    ProjectRead,
    ProjectStatus,
    ProjectType,
    ProjectUpdate,
)
from app.schemas.setup_plans import GenerateSetupPlansRequest, SetupPlanRead
from app.services import execution_service, repositories
from app.services.discovery_service import DiscoveryService, get_discovery_service
from app.services.orchestration_service import OrchestrationService, get_orchestration_service
from app.services.setup_plan_service import SetupPlanService, get_setup_plan_service

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]
AnalysisServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]
DiscoveryServiceDep = Annotated[DiscoveryService, Depends(get_discovery_service)]
OrchestrationServiceDep = Annotated[OrchestrationService, Depends(get_orchestration_service)]
SetupPlanServiceDep = Annotated[SetupPlanService, Depends(get_setup_plan_service)]


@router.get("", response_model=list[ProjectRead])
def list_projects(
    db: DbSession,
    current_user: CurrentUser,
    project_status: Annotated[ProjectStatus | None, Query(alias="status")] = None,
    project_type: ProjectType | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ProjectRead]:
    projects = repositories.list_projects(
        db,
        user_id=current_user.id,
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
    current_user: CurrentUser,
) -> ProjectRead:
    project = repositories.create_project(db, payload, user_id=current_user.id)
    return ProjectRead.model_validate(project)


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> ProjectRead:
    project = repositories.get_project(db, project_id, user_id=current_user.id)
    return ProjectRead.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    db: DbSession,
    current_user: CurrentUser,
) -> ProjectRead:
    project = repositories.update_project(db, project_id, payload, user_id=current_user.id)
    return ProjectRead.model_validate(project)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_project(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> Response:
    repositories.delete_project(db, project_id, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{project_id}/activity", response_model=list[ActivityLogRead])
def list_project_activity(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ActivityLogRead]:
    # Verify the project exists and belongs to current_user so unknown IDs return 404.
    repositories.get_project(db, project_id, user_id=current_user.id)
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
    current_user: CurrentUser,
) -> ProjectAnalysisRead:
    repositories.assert_project_owner(db, project_id, current_user.id)
    record = service.analyze_and_persist(db, project_id, payload)
    return ProjectAnalysisRead.model_validate(record)


@router.get("/{project_id}/analyses", response_model=list[ProjectAnalysisRead])
def list_project_analyses(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ProjectAnalysisRead]:
    repositories.assert_project_owner(db, project_id, current_user.id)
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
    current_user: CurrentUser,
    payload: DiscoverProjectRequest | None = None,
) -> DiscoveryResultResponse:
    repositories.assert_project_owner(db, project_id, current_user.id)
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
    current_user: CurrentUser,
) -> ProjectRecommendationsResponse:
    repositories.assert_project_owner(db, project_id, current_user.id)
    return service.get_project_recommendations(db, project_id)


@router.post(
    "/{project_id}/setup-plans",
    response_model=list[SetupPlanRead],
    status_code=status.HTTP_201_CREATED,
)
def generate_project_setup_plans(
    project_id: uuid.UUID,
    payload: GenerateSetupPlansRequest,
    db: DbSession,
    service: SetupPlanServiceDep,
    current_user: CurrentUser,
) -> list[SetupPlanRead]:
    repositories.assert_project_owner(db, project_id, current_user.id)
    return service.generate_plans(db, project_id, payload)


@router.get(
    "/{project_id}/setup-plans",
    response_model=list[SetupPlanRead],
    status_code=status.HTTP_200_OK,
)
def list_project_setup_plans(
    project_id: uuid.UUID,
    db: DbSession,
    service: SetupPlanServiceDep,
    current_user: CurrentUser,
    plan_status: Annotated[SetupPlanStatus | None, Query(alias="status")] = None,
) -> list[SetupPlanRead]:
    repositories.assert_project_owner(db, project_id, current_user.id)
    return service.list_plans(db, project_id, status=plan_status)


@router.post(
    "/{project_id}/execution-jobs",
    response_model=ExecutionJobRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_project_execution_job(
    project_id: uuid.UUID,
    payload: CreateExecutionJobRequest,
    db: DbSession,
    current_user: CurrentUser,
) -> ExecutionJobRead:
    repositories.assert_project_owner(db, project_id, current_user.id)
    job = await execution_service.create_and_dispatch_job(db, project_id, payload)
    return ExecutionJobRead.model_validate(job)


@router.get(
    "/{project_id}/execution-jobs",
    response_model=list[ExecutionJobRead],
    status_code=status.HTTP_200_OK,
)
def list_project_execution_jobs(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
    job_status: Annotated[str | None, Query(alias="status")] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ExecutionJobRead]:
    repositories.get_project(db, project_id, user_id=current_user.id)
    jobs = repositories.list_jobs(
        db,
        project_id=project_id,
        status=job_status,
        limit=limit,
        offset=offset,
    )
    return [ExecutionJobRead.model_validate(job) for job in jobs]


@router.post(
    "/{project_id}/agent-tasks",
    response_model=TaskRunRead,
    status_code=status.HTTP_201_CREATED,
)
def submit_project_agent_task(
    project_id: uuid.UUID,
    payload: TaskSubmissionRequest,
    db: DbSession,
    service: OrchestrationServiceDep,
    current_user: CurrentUser,
) -> TaskRunRead:
    repositories.assert_project_owner(db, project_id, current_user.id)
    return service.submit_and_plan(db, project_id, payload)


@router.get(
    "/{project_id}/agent-tasks",
    response_model=list[TaskRunRead],
    status_code=status.HTTP_200_OK,
)
def list_project_agent_tasks(
    project_id: uuid.UUID,
    db: DbSession,
    service: OrchestrationServiceDep,
    current_user: CurrentUser,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[TaskRunRead]:
    repositories.assert_project_owner(db, project_id, current_user.id)
    return service.list_runs(db, project_id, limit=limit, offset=offset)
