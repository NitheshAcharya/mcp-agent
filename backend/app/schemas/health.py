"""Health check response schemas."""

from typing import Literal

from pydantic import BaseModel


class DatabaseHealth(BaseModel):
    """Connectivity status for the configured database."""

    configured: bool
    status: Literal["connected", "not_configured", "unavailable"]
    message: str


class HealthResponse(BaseModel):
    """Overall service health check response."""

    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    database: DatabaseHealth
