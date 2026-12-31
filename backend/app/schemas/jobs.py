"""Execution job response schemas (read-only in Phase 3)."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class ExecutionJobRead(BaseModel):
    """Serialized execution job record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None = None
    job_type: str
    status: str
    approval_status: str
    result: dict[str, Any]
    created_at: datetime
    updated_at: datetime
