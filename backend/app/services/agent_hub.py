"""Authenticated WebSocket connection hub for paired local companion agents."""

from __future__ import annotations

import asyncio
import hmac
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import WebSocket

from app.core.config import settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)


def verify_agent_token(provided_token: str | None) -> bool:
    """Fail-closed constant-time verification for local agent shared or paired tokens."""
    candidate = (provided_token or "").strip()
    if not candidate:
        return False
    expected = settings.local_agent_token.strip()
    if expected and hmac.compare_digest(candidate, expected):
        return True
    return agent_hub.is_valid_paired_token(candidate)


class AgentHub:
    """Tracks live authenticated local agent WebSocket connections in memory."""

    def __init__(self) -> None:
        self._connections: dict[str, WebSocket] = {}
        self._pending_requests: dict[str, tuple[str, asyncio.Future[dict[str, Any]]]] = {}
        self._lock = asyncio.Lock()
        self._last_auth_error: str | None = None
        self._pairing_codes: dict[str, datetime] = {}
        self._paired_tokens: set[str] = set()

    def create_pairing_code(self, ttl_seconds: int = 300) -> tuple[str, datetime]:
        """Generate a short-lived, single-use pairing code for a local agent."""
        now = datetime.now(UTC)
        expired = [k for k, exp in self._pairing_codes.items() if exp <= now]
        for k in expired:
            self._pairing_codes.pop(k, None)

        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        suffix = "".join(secrets.choice(alphabet) for _ in range(6))
        code = f"PAIR-{suffix}"
        expires_at = now + timedelta(seconds=ttl_seconds)
        self._pairing_codes[code] = expires_at
        return code, expires_at

    def exchange_pairing_code(self, raw_code: str) -> str | None:
        """Validate and consume a pairing code, returning a per-device agent token."""
        code = (raw_code or "").strip().upper()
        if not code:
            return None
        expires_at = self._pairing_codes.pop(code, None)
        if expires_at is None or expires_at <= datetime.now(UTC):
            return None
        token = f"agt_{secrets.token_urlsafe(32)}"
        self._paired_tokens.add(token)
        return token

    def is_valid_paired_token(self, candidate: str) -> bool:
        """Constant-time check against active paired device tokens."""
        return any(hmac.compare_digest(candidate, tok) for tok in self._paired_tokens)

    @property
    def last_auth_error(self) -> str | None:
        return self._last_auth_error

    def record_auth_failure(self, message: str) -> None:
        self._last_auth_error = message

    def clear_auth_failure(self) -> None:
        self._last_auth_error = None

    async def register(self, agent_id: str, ws: WebSocket) -> None:
        """Register an active WebSocket connection for ``agent_id``."""
        async with self._lock:
            self._connections[agent_id] = ws
            self._last_auth_error = None
        logger.info("Local agent connected (agent_id=%s).", agent_id)

    async def disconnect(self, agent_id: str, ws: WebSocket | None = None) -> None:
        """Remove ``agent_id`` if its active connection matches ``ws`` (or unconditionally)."""
        removed = False
        orphaned_futures: list[asyncio.Future[dict[str, Any]]] = []
        async with self._lock:
            current = self._connections.get(agent_id)
            if current is not None and (ws is None or current is ws):
                self._connections.pop(agent_id, None)
                removed = True
                to_remove = [
                    req_id
                    for req_id, (req_agent_id, _) in self._pending_requests.items()
                    if req_agent_id == agent_id
                ]
                for req_id in to_remove:
                    _, fut = self._pending_requests.pop(req_id)
                    orphaned_futures.append(fut)
        for fut in orphaned_futures:
            if not fut.done():
                fut.set_exception(
                    AppError(
                        "Local agent disconnected before completing the request.",
                        code="agent_offline",
                        status_code=503,
                    )
                )
        if removed:
            logger.info("Local agent disconnected (agent_id=%s).", agent_id)

    def is_connected(self, agent_id: str) -> bool:
        return agent_id in self._connections

    def connected_agent_ids(self) -> list[str]:
        return list(self._connections.keys())

    def select_agent(self, preferred_agent_id: str | None = None) -> str | None:
        """Select a connected agent, honoring ``preferred_agent_id`` when specified."""
        if preferred_agent_id is not None:
            cleaned = preferred_agent_id.strip()
            if not cleaned:
                return None
            return cleaned if cleaned in self._connections else None
        for agent_id in self._connections:
            return agent_id
        return None

    async def send_json(self, agent_id: str, payload: dict[str, Any]) -> bool:
        """Send a JSON payload to the connected agent; return False if unavailable."""
        async with self._lock:
            ws = self._connections.get(agent_id)
        if ws is None:
            return False
        try:
            await ws.send_json(payload)
            return True
        except Exception as exc:  # noqa: BLE001 - treat transport faults as disconnect
            logger.warning(
                "Failed sending message type=%r to agent_id=%s (%s).",
                payload.get("type"),
                agent_id,
                type(exc).__name__,
            )
            await self.disconnect(agent_id, ws)
            return False

    async def dispatch_job(self, agent_id: str, payload: dict[str, Any]) -> bool:
        """Dispatch an approved ``execute_job`` payload to ``agent_id``."""
        message = dict(payload)
        message["type"] = "execute_job"
        return await self.send_json(agent_id, message)

    async def cancel_job(self, agent_id: str, job_id: str) -> bool:
        """Send a ``cancel_job`` command for ``job_id`` to ``agent_id``."""
        return await self.send_json(
            agent_id,
            {
                "type": "cancel_job",
                "job_id": str(job_id),
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )

    async def request_agent(
        self,
        agent_id: str,
        msg_type: str,
        payload: dict[str, Any],
        *,
        timeout: float = 20.0,
    ) -> dict[str, Any]:
        """Send an RPC message to ``agent_id`` and await the correlated response."""
        request_id = str(uuid.uuid4())
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()

        async with self._lock:
            if agent_id not in self._connections:
                raise AppError(
                    "Local agent is not currently connected.",
                    code="agent_offline",
                    status_code=503,
                )
            self._pending_requests[request_id] = (agent_id, future)

        message = dict(payload)
        message["type"] = msg_type
        message["request_id"] = request_id
        message.setdefault("timestamp", datetime.now(UTC).isoformat())

        try:
            sent = await self.send_json(agent_id, message)
            if not sent:
                raise AppError(
                    "Local agent is disconnected or unreachable.",
                    code="agent_offline",
                    status_code=503,
                )
            return await asyncio.wait_for(future, timeout=timeout)
        except TimeoutError as exc:
            raise AppError(
                f"Local agent timed out waiting for '{msg_type}' response.",
                code="agent_timeout",
                status_code=504,
            ) from exc
        finally:
            async with self._lock:
                self._pending_requests.pop(request_id, None)

    def resolve_request(self, message: dict[str, Any]) -> bool:
        """Resolve a pending RPC future from an incoming agent response message."""
        request_id = str(message.get("request_id") or "").strip()
        if not request_id:
            return False
        entry = self._pending_requests.pop(request_id, None)
        if entry is None:
            return False
        _, future = entry
        if not future.done():
            future.set_result(dict(message))
            return True
        return False


agent_hub = AgentHub()


def get_agent_hub() -> AgentHub:
    """Return the process-wide authenticated local agent WebSocket hub."""
    return agent_hub
