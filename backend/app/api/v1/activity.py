"""Global activity log endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.db.session import get_db
from app.schemas.activity_logs import ActivityLogRead
from app.services import repositories

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[ActivityLogRead])
def list_activity(
    db: DbSession,
    current_user: CurrentUser,
    project_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ActivityLogRead]:
    if project_id is not None:
        repositories.assert_project_owner(db, project_id, current_user.id)
    entries = repositories.list_activity_logs(
        db,
        project_id=project_id,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    return [ActivityLogRead.model_validate(entry) for entry in entries]
