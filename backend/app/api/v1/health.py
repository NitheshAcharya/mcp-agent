"""Health check endpoint."""

from fastapi import APIRouter

from app.core.config import settings
from app.db.session import check_database_health
from app.schemas.health import DatabaseHealth, HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    db_health = check_database_health()
    overall_status = "ok" if db_health["status"] == "connected" else "degraded"
    return HealthResponse(
        status=overall_status,
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        database=DatabaseHealth(**db_health),
    )
