"""Local companion agent status and authenticated WebSocket endpoints (Phase 7)."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.db.session import get_db, get_session_factory, is_database_available_for_use
from app.schemas.execution import AgentsStatusResponse
from app.services import execution_service, mcp_runtime_service, repositories
from app.services.agent_hub import agent_hub, verify_agent_token

logger = logging.getLogger(__name__)

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]


def _run_with_session(operation: Callable[[Session], None]) -> None:
    """Execute a synchronous database operation using its own scoped session."""
    session_factory = get_session_factory()
    with session_factory() as db:
        operation(db)


async def _run_db_operation(operation: Callable[[Session], None]) -> None:
    """Run SQLAlchemy work off the event loop so WebSocket keepalive stays responsive."""
    if not is_database_available_for_use():
        return
    await asyncio.to_thread(_run_with_session, operation)



def _format_os_info(raw_os_info: Any) -> str:
    if isinstance(raw_os_info, str):
        return raw_os_info.strip()
    if isinstance(raw_os_info, dict):
        system = str(raw_os_info.get("system") or "").strip()
        release = str(raw_os_info.get("release") or "").strip()
        machine = str(raw_os_info.get("machine") or "").strip()
        python_version = str(raw_os_info.get("python_version") or "").strip()
        parts = [part for part in (system, release) if part]
        summary = " ".join(parts)
        if machine:
            summary = f"{summary} ({machine})" if summary else machine
        if python_version:
            summary = f"{summary} Python {python_version}" if summary else f"Python {python_version}"
        return summary or json.dumps(raw_os_info, default=str)
    return ""


@router.get("/status", response_model=AgentsStatusResponse)
def get_agents_status(db: DbSession, response: Response) -> AgentsStatusResponse:
    """Return persisted local companion agents merged with live WebSocket state."""
    response.headers["Cache-Control"] = "no-store"
    return execution_service.get_agents_status(db, hub=agent_hub)


class PairCodeResponse(BaseModel):
    code: str
    expires_in_seconds: int
    expires_at: str


class PairExchangeRequest(BaseModel):
    code: str = Field(..., min_length=4, max_length=32)


class PairExchangeResponse(BaseModel):
    agent_token: str
    token_type: str = "bearer"


@router.post("/pair-code", response_model=PairCodeResponse)
def create_agent_pair_code(response: Response) -> PairCodeResponse:
    """Create a short-lived one-time pairing code so users can connect without manual tokens."""
    response.headers["Cache-Control"] = "no-store"
    ttl = 300
    code, expires_at = agent_hub.create_pairing_code(ttl_seconds=ttl)
    return PairCodeResponse(
        code=code,
        expires_in_seconds=ttl,
        expires_at=expires_at.isoformat(),
    )


@router.post("/pair", response_model=PairExchangeResponse)
def exchange_agent_pair_code(
    payload: PairExchangeRequest,
    response: Response,
) -> PairExchangeResponse:
    """Exchange a one-time pairing code for a per-device Local Agent token."""
    response.headers["Cache-Control"] = "no-store"
    token = agent_hub.exchange_pairing_code(payload.code)
    if token is None:
        raise HTTPException(
            status_code=401,
            detail="Pairing code is invalid or expired. Generate a new pairing command from the dashboard.",
        )
    return PairExchangeResponse(agent_token=token)


@router.websocket("/ws")
async def agent_websocket_endpoint(websocket: WebSocket) -> None:
    """Authenticated WebSocket channel for strictly outbound local companion agents."""
    provided_token = websocket.headers.get("x-agent-token")
    if not verify_agent_token(provided_token):
        if settings.is_local_agent_auth_configured:
            agent_hub.record_auth_failure(
                "Local Agent authentication failed: shared LOCAL_AGENT_TOKEN did not match backend configuration."
            )
        logger.warning("Rejected unauthenticated local agent WebSocket connection.")
        await websocket.close(code=4401)
        return

    await websocket.accept()
    registered_agent_id: str | None = None

    try:
        while True:
            try:
                raw_text = await websocket.receive_text()
                message = json.loads(raw_text)
            except json.JSONDecodeError:
                logger.warning("Ignoring malformed non-JSON WebSocket message from agent.")
                continue

            if not isinstance(message, dict):
                logger.warning("Ignoring non-object JSON WebSocket message from agent.")
                continue

            msg_type = str(message.get("type") or "").strip()

            if msg_type == "register":
                agent_id = str(message.get("agent_id") or "").strip()
                if not agent_id:
                    logger.warning("Ignoring register message missing agent_id.")
                    continue

                if registered_agent_id and registered_agent_id != agent_id:
                    await agent_hub.disconnect(registered_agent_id, websocket)

                registered_agent_id = agent_id
                await agent_hub.register(agent_id, websocket)

                name = str(message.get("agent_name") or message.get("name") or "").strip()
                agent_version = str(message.get("agent_version") or "").strip()
                os_info = _format_os_info(message.get("os_info"))
                raw_caps = message.get("capabilities")
                capabilities = raw_caps if isinstance(raw_caps, dict) else {}

                try:
                    await _run_db_operation(
                        lambda db, agent_id=agent_id, name=name, agent_version=agent_version, os_info=os_info, capabilities=capabilities: repositories.upsert_local_agent(
                            db,
                            agent_id=agent_id,
                            name=name,
                            status="online",
                            agent_version=agent_version,
                            os_info=os_info,
                            capabilities=capabilities,
                        )
                    )
                except AppError as exc:
                    logger.warning(
                        "Could not persist local agent registration for %s (%s).",
                        agent_id,
                        exc.code,
                    )

                await websocket.send_json(
                    {
                        "type": "registered",
                        "agent_id": agent_id,
                        "heartbeat_interval_seconds": (
                            settings.local_agent_heartbeat_interval_seconds
                        ),
                        "timestamp": datetime.now(UTC).isoformat(),
                    }
                )
                continue

            if msg_type == "heartbeat":
                if not registered_agent_id:
                    logger.warning("Ignoring heartbeat before agent registration.")
                    continue
                hb_agent_id = registered_agent_id
                now = datetime.now(UTC)
                try:
                    await _run_db_operation(
                        lambda db, hb_agent_id=hb_agent_id, now=now: repositories.update_local_agent_heartbeat(
                            db,
                            hb_agent_id,
                            heartbeat_at=now,
                        )
                    )
                except AppError as exc:
                    logger.warning(
                        "Could not persist heartbeat for %s (%s).",
                        hb_agent_id,
                        exc.code,
                    )
                await websocket.send_json(
                    {
                        "type": "heartbeat_ack",
                        "agent_id": hb_agent_id or None,
                        "timestamp": now.isoformat(),
                    }
                )
                continue

            if msg_type == "job_update":
                if not registered_agent_id:
                    logger.warning("Ignoring job_update before agent registration.")
                    continue
                update_agent_id = registered_agent_id
                try:
                    await _run_db_operation(
                        lambda db, update_agent_id=update_agent_id, message=message: execution_service.handle_agent_job_update(
                            db,
                            update_agent_id,
                            message,
                        )
                    )
                except AppError as exc:
                    logger.warning(
                        "Rejected job_update from agent_id=%s (%s: %s).",
                        update_agent_id,
                        exc.code,
                        exc.message,
                    )
                continue

            if msg_type == "job_cancel_ack":
                if not registered_agent_id:
                    continue
                job_id = str(message.get("job_id") or "").strip()
                logger.info(
                    "Received job_cancel_ack from agent_id=%s for job_id=%s.",
                    registered_agent_id,
                    job_id,
                )
                if job_id:
                    cancel_agent_id = registered_agent_id

                    def _mark_cancelled(
                        db: Session,
                        job_id: str = job_id,
                        cancel_agent_id: str = cancel_agent_id,
                    ) -> None:
                        job = repositories.get_job(db, job_id)
                        if (
                            job.agent_id == cancel_agent_id
                            and job.status not in execution_service.TERMINAL_STATUSES
                        ):
                            now = datetime.now(UTC)
                            repositories.update_execution_job_progress(
                                db,
                                job.id,
                                status="cancelled",
                                agent_id=cancel_agent_id,
                                current_step="Cancelled by agent",
                                completed_at=now,
                                log_entry={
                                    "timestamp": now.isoformat(),
                                    "status": "cancelled",
                                    "step": "Cancelled by agent",
                                    "message": "Local agent acknowledged job cancellation.",
                                },
                            )

                    try:
                        await _run_db_operation(_mark_cancelled)
                    except AppError as exc:
                        logger.warning(
                            "Ignoring job_cancel_ack for job_id=%s (%s).",
                            job_id,
                            exc.code,
                        )
                continue

            if msg_type in {
                "mcp_health_result",
                "mcp_credential_result",
                "mcp_tools_result",
                "mcp_tool_call_result",
            }:
                if not registered_agent_id:
                    logger.warning("Ignoring %s before agent registration.", msg_type)
                    continue
                if not agent_hub.resolve_request(message):
                    logger.debug(
                        "Ignoring unmatched %s from agent_id=%s (request_id=%r).",
                        msg_type,
                        registered_agent_id,
                        message.get("request_id"),
                    )
                continue

            if msg_type == "mcp_connection_event":
                if not registered_agent_id:
                    logger.warning("Ignoring mcp_connection_event before agent registration.")
                    continue
                event_agent_id = registered_agent_id
                try:
                    await _run_db_operation(
                        lambda db, event_agent_id=event_agent_id, message=message: mcp_runtime_service.handle_connection_event(
                            db,
                            event_agent_id,
                            message,
                        )
                    )
                except AppError as exc:
                    logger.warning(
                        "Rejected mcp_connection_event from agent_id=%s (%s: %s).",
                        event_agent_id,
                        exc.code,
                        exc.message,
                    )
                continue

            logger.debug(
                "Ignoring unrecognized WebSocket message type=%r from agent_id=%s.",
                msg_type,
                registered_agent_id,
            )
    except WebSocketDisconnect:
        logger.info("Local agent WebSocket disconnected (agent_id=%s).", registered_agent_id)
    except Exception as exc:  # noqa: BLE001 - ensure clean offline cleanup
        logger.warning(
            "Local agent WebSocket terminated unexpectedly (agent_id=%s, error=%s).",
            registered_agent_id,
            type(exc).__name__,
        )
    finally:
        if registered_agent_id:
            await agent_hub.disconnect(registered_agent_id, websocket)
            if not agent_hub.is_connected(registered_agent_id) and is_database_available_for_use():
                offline_agent_id = registered_agent_id
                try:
                    _run_with_session(
                        lambda db, offline_agent_id=offline_agent_id: repositories.set_local_agent_status(
                            db,
                            offline_agent_id,
                            "offline",
                        )
                    )
                except AppError as exc:
                    logger.warning(
                        "Could not mark agent %s offline (%s).",
                        offline_agent_id,
                        exc.code,
                    )
