"""Periodic background health monitor for registered MCP servers."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from local_agent.core.redaction import redact_secrets
from local_agent.mcp_client_management.lifecycle import MCPConnectionManager

logger = logging.getLogger(__name__)

EmitEventFn = Callable[[dict[str, Any]], Awaitable[bool]]


class MCPConnectionMonitor:
    """Periodically checks registered MCP servers and emits events on state transitions."""

    def __init__(
        self,
        connection_manager: MCPConnectionManager,
        emit_event: EmitEventFn | None = None,
        *,
        interval_seconds: float = 60.0,
        auto_reconnect: bool = True,
    ) -> None:
        self._connection_manager = connection_manager
        self._emit_event = emit_event
        self._interval_seconds = max(1.0, float(interval_seconds))
        self._auto_reconnect = auto_reconnect

        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._last_reported_status: dict[str, str] = {}

    def start(self) -> None:
        """Start the periodic monitoring loop if not already running."""
        if self._task is not None and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="mcp-connection-monitor")

    async def stop(self) -> None:
        """Stop the periodic monitoring loop gracefully."""
        self._stop_event.set()
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None

    async def run_once(self) -> list[dict[str, Any]]:
        """Run one monitoring pass across all registered servers."""
        emitted_events: list[dict[str, Any]] = []
        for state in self._connection_manager.list_states():
            if self._stop_event.is_set():
                break

            server_id = state.server_id
            previous_status = self._last_reported_status.get(server_id)
            result = await self._connection_manager.check_health(server_id)
            new_status = str(result.get("connection_status") or "unhealthy")

            if (
                self._auto_reconnect
                and previous_status == "connected"
                and new_status in {"disconnected", "unhealthy"}
            ):
                logger.info(
                    "MCP server %s transitioned %s -> %s; attempting controlled reconnect.",
                    server_id,
                    previous_status,
                    new_status,
                )
                result = await self._connection_manager.reconnect(server_id)
                new_status = str(result.get("connection_status") or new_status)

            if previous_status is None or previous_status != new_status:
                self._last_reported_status[server_id] = new_status
                event_payload = {
                    "type": "mcp_connection_event",
                    "server_id": server_id,
                    "installation_id": result.get("installation_id"),
                    "connection_status": new_status,
                    "previous_status": previous_status,
                    "initialized_ok": bool(result.get("initialized_ok", False)),
                    "transport": result.get("transport"),
                    "latency_ms": result.get("latency_ms"),
                    "error_message": result.get("error_message"),
                    "timestamp": datetime.now(UTC).isoformat(),
                }
                emitted_events.append(event_payload)
                if self._emit_event is not None:
                    try:
                        await self._emit_event(event_payload)
                    except Exception as exc:  # noqa: BLE001 - keep monitor loop resilient
                        logger.warning(
                            "Failed to emit mcp_connection_event for %s: %s",
                            server_id,
                            redact_secrets(str(exc)),
                        )

        return emitted_events

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self._interval_seconds)
                return
            except TimeoutError:
                pass

            if self._stop_event.is_set():
                return

            try:
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - never crash monitor loop
                logger.warning(
                    "Unexpected error in MCPConnectionMonitor pass: %s",
                    redact_secrets(str(exc)),
                )
