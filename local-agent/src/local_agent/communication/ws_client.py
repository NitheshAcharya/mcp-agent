"""Strictly outbound authenticated WebSocket client for backend communication."""

from __future__ import annotations

import asyncio
import json
import logging
import platform
import random
import threading
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from websockets.asyncio.client import connect as ws_connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from local_agent.core.config import Settings
from local_agent.core.redaction import redact_payload, redact_secrets

logger = logging.getLogger(__name__)

ReportUpdateFn = Callable[..., Awaitable[None]]
IsCancelledFn = Callable[[], bool]
JobHandler = Callable[[dict[str, Any], ReportUpdateFn, IsCancelledFn], Awaitable[dict[str, Any] | None]]
RpcHandler = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any] | None]]
CapabilitiesProvider = Callable[[], dict[str, Any]]
ConnectFn = Callable[..., Any]
ExtraSecretsProvider = Callable[[], Sequence[str]]

_RPC_RESULT_TYPE_MAP: dict[str, str] = {
    "mcp_health_check": "mcp_health_result",
    "mcp_reconnect": "mcp_health_result",
    "mcp_credential_set": "mcp_credential_result",
    "mcp_credential_check": "mcp_credential_result",
    "mcp_discover_tools": "mcp_tools_result",
    "mcp_call_tool": "mcp_tool_call_result",
}


class AgentWebSocketClient:
    """Maintains an outbound-only authenticated WebSocket session with the backend.

    No inbound HTTP or WebSocket server is ever opened by this client.
    """

    def __init__(
        self,
        settings: Settings,
        job_handler: JobHandler,
        capabilities_provider: CapabilitiesProvider | None = None,
        connect_fn: ConnectFn | None = None,
        extra_secrets_provider: ExtraSecretsProvider | None = None,
        rpc_handler: RpcHandler | None = None,
    ) -> None:
        self.settings = settings
        self._job_handler = job_handler
        self._capabilities_provider = capabilities_provider
        self._connect_fn: ConnectFn = connect_fn or ws_connect
        self._extra_secrets_provider = extra_secrets_provider
        self._rpc_handler = rpc_handler

        self._stop_event = asyncio.Event()
        self._send_lock = asyncio.Lock()
        self._active_tasks: dict[str, asyncio.Task[None]] = {}
        self._rpc_tasks: set[asyncio.Task[None]] = set()
        self._cancel_events: dict[str, threading.Event] = {}
        self._heartbeat_task: asyncio.Task[None] | None = None
        self._current_ws: Any | None = None

    def _collect_extra_secrets(self) -> list[str]:
        secrets: list[str] = []
        if self.settings.agent_token:
            secrets.append(self.settings.agent_token)
        if self._extra_secrets_provider is not None:
            secrets.extend(s for s in self._extra_secrets_provider() if s)
        return secrets

    def _build_register_payload(self) -> dict[str, Any]:
        capabilities: dict[str, Any] = {}
        if self._capabilities_provider is not None:
            capabilities = self._capabilities_provider()
        return {
            "type": "register",
            "agent_id": self.settings.agent_id,
            "agent_name": self.settings.agent_name,
            "agent_version": self.settings.agent_version,
            "os_info": {
                "system": platform.system(),
                "release": platform.release(),
                "version": platform.version(),
                "machine": platform.machine(),
                "python_version": platform.python_version(),
            },
            "capabilities": capabilities,
        }

    async def _send_json(self, ws: Any, payload: dict[str, Any]) -> bool:
        sanitized = redact_payload(payload, extra_secrets=self._collect_extra_secrets())
        encoded = json.dumps(sanitized, default=str)
        async with self._send_lock:
            try:
                await ws.send(encoded)
                return True
            except ConnectionClosed:
                logger.warning("WebSocket closed while sending message type=%s", payload.get("type"))
                return False
            except (WebSocketException, OSError) as exc:
                safe_error = redact_secrets(str(exc), extra_secrets=self._collect_extra_secrets())
                logger.warning(
                    "Failed to send WebSocket message type=%s: %s",
                    payload.get("type"),
                    safe_error,
                )
                return False

    async def emit_event(self, payload: dict[str, Any]) -> bool:
        """Emit an unsolicited outbound event if the WebSocket session is active."""
        ws = self._current_ws
        if ws is None or self._stop_event.is_set():
            return False
        return await self._send_json(ws, payload)

    async def _heartbeat_loop(self, ws: Any) -> None:
        interval = max(1.0, float(self.settings.heartbeat_interval_seconds))
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval)
                return
            except TimeoutError:
                pass

            sent = await self._send_json(
                ws,
                {
                    "type": "heartbeat",
                    "agent_id": self.settings.agent_id,
                    "timestamp": datetime.now(UTC).isoformat(),
                },
            )
            if not sent:
                return

    async def _handle_message(self, ws: Any, raw_message: str | bytes) -> None:
        try:
            text = raw_message.decode("utf-8") if isinstance(raw_message, bytes) else raw_message
            message = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Received malformed non-JSON message from backend; ignoring.")
            return

        if not isinstance(message, dict):
            logger.warning("Received non-object JSON message from backend; ignoring.")
            return

        msg_type = message.get("type")
        if msg_type == "registered":
            logger.info(
                "Agent registered with backend (agent_id=%s).",
                self.settings.agent_id,
            )
            return

        if msg_type == "heartbeat_ack":
            logger.debug("Heartbeat acknowledged by backend.")
            return

        if msg_type == "execute_job":
            await self._handle_execute_job(ws, message)
            return

        if msg_type == "cancel_job":
            await self._handle_cancel_job(ws, message)
            return

        if isinstance(msg_type, str) and msg_type in _RPC_RESULT_TYPE_MAP:
            self._dispatch_rpc(ws, msg_type, message)
            return

        logger.debug("Ignoring unrecognized backend message type=%r", msg_type)

    def _dispatch_rpc(self, ws: Any, msg_type: str, message: dict[str, Any]) -> None:
        if self._rpc_handler is None:
            logger.warning("Received %s RPC but no rpc_handler is configured.", msg_type)
            return
        task = asyncio.create_task(
            self._run_rpc(ws, msg_type, message),
            name=f"mcp-rpc-{msg_type}",
        )
        self._rpc_tasks.add(task)
        task.add_done_callback(self._rpc_tasks.discard)

    async def _run_rpc(self, ws: Any, msg_type: str, message: dict[str, Any]) -> None:
        assert self._rpc_handler is not None
        request_id = message.get("request_id")
        extra_secrets = self._collect_extra_secrets()
        raw_secret = message.get("value") if msg_type == "mcp_credential_set" else None
        if isinstance(raw_secret, str) and raw_secret:
            extra_secrets.append(raw_secret)

        try:
            response = await self._rpc_handler(msg_type, message)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - return sanitized RPC error
            safe_error = redact_secrets(str(exc), extra_secrets=extra_secrets)
            logger.warning("RPC %s failed: %s", msg_type, safe_error)
            response = {
                "type": _RPC_RESULT_TYPE_MAP.get(msg_type, "mcp_rpc_error"),
                "request_id": request_id,
                "server_id": message.get("server_id"),
                "success": False,
                "error_message": safe_error,
                "timestamp": datetime.now(UTC).isoformat(),
            }

        if response is None:
            return

        if request_id is not None and "request_id" not in response:
            response["request_id"] = request_id

        target_ws = self._current_ws or ws
        sanitized_response = redact_payload(response, extra_secrets=extra_secrets)
        await self._send_json(target_ws, sanitized_response)

    async def _handle_execute_job(self, ws: Any, message: dict[str, Any]) -> None:
        nested_job = message.get("job")
        raw_payload = nested_job if isinstance(nested_job, dict) else message
        job_payload = {k: v for k, v in raw_payload.items() if k not in {"type", "server_name"}}
        job_id = str(message.get("job_id") or job_payload.get("id") or "")
        approval_status = str(
            message.get("approval_status") or job_payload.get("approval_status") or ""
        )

        if not job_id:
            logger.warning("Received execute_job message without job_id; ignoring.")
            return

        # Enforce explicit approval immediately before spawning any execution task.
        if approval_status != "approved":
            logger.warning(
                "Refusing unapproved job_id=%s (approval_status=%r).",
                job_id,
                approval_status,
            )
            await self._send_json(
                ws,
                {
                    "type": "job_update",
                    "job_id": job_id,
                    "status": "failed",
                    "message": "Job execution refused because approval_status is not 'approved'.",
                    "error": f"Unapproved job refused (approval_status={approval_status or 'missing'}).",
                    "result": {"approval_status": approval_status or "missing"},
                    "timestamp": datetime.now(UTC).isoformat(),
                },
            )
            return

        existing = self._active_tasks.get(job_id)
        if existing is not None and not existing.done():
            logger.warning("Job %s is already active; ignoring duplicate execute_job.", job_id)
            return

        cancel_event = threading.Event()
        self._cancel_events[job_id] = cancel_event
        task = asyncio.create_task(
            self._run_job(ws, job_id, job_payload, cancel_event),
            name=f"mcp-job-{job_id}",
        )
        self._active_tasks[job_id] = task

    async def _run_job(
        self,
        ws: Any,
        job_id: str,
        job_payload: dict[str, Any],
        cancel_event: threading.Event,
    ) -> None:
        extra_secrets = self._collect_extra_secrets()

        async def report_update(
            update: dict[str, Any] | None = None,
            *,
            status: str | None = None,
            step: str | None = None,
            message: str | None = None,
            progress: float | None = None,
            result: dict[str, Any] | None = None,
            error: str | None = None,
            **extra: Any,
        ) -> None:
            payload: dict[str, Any] = {}
            if update is not None:
                payload.update(update)
            if status is not None:
                payload["status"] = status
            if step is not None:
                payload["step"] = step
            if message is not None:
                payload["message"] = message
            if progress is not None:
                payload["progress"] = progress
            if result is not None:
                payload["result"] = result
            if error is not None:
                payload["error"] = error
            if extra:
                payload.update(extra)

            payload["type"] = "job_update"
            payload["job_id"] = job_id
            payload.setdefault("timestamp", datetime.now(UTC).isoformat())
            target_ws = self._current_ws or ws
            await self._send_json(target_ws, payload)

        try:
            outcome = await self._job_handler(
                job_payload,
                report_update,
                cancel_event.is_set,
            )
            if cancel_event.is_set():
                return

            if isinstance(outcome, dict):
                final_status = str(outcome.get("status") or "succeeded")
                final_result = outcome.get("result", outcome)
                final_error = outcome.get("error")
                final_message = outcome.get("message")
                update_payload: dict[str, Any] = {
                    "status": final_status,
                    "result": final_result,
                }
                if final_message is not None:
                    update_payload["message"] = final_message
                if final_error is not None:
                    update_payload["error"] = final_error
                await report_update(update_payload)
        except asyncio.CancelledError:
            cancel_event.set()
            logger.info("Job %s cancelled.", job_id)
            raise
        except Exception as exc:
            safe_error = redact_secrets(str(exc), extra_secrets=extra_secrets)
            logger.exception("Job %s failed: %s", job_id, safe_error)
            await report_update(
                status="failed",
                message="Job execution failed.",
                error=safe_error,
            )
        finally:
            self._active_tasks.pop(job_id, None)
            self._cancel_events.pop(job_id, None)

    async def _handle_cancel_job(self, ws: Any, message: dict[str, Any]) -> None:
        job_id = str(message.get("job_id") or "")
        if not job_id:
            logger.warning("Received cancel_job message without job_id; ignoring.")
            return

        cancel_event = self._cancel_events.get(job_id)
        if cancel_event is not None:
            cancel_event.set()

        task = self._active_tasks.get(job_id)
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        await self._send_json(
            ws,
            {
                "type": "job_cancel_ack",
                "job_id": job_id,
                "status": "cancelled",
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )

    async def _cancel_background_tasks(self) -> None:
        if self._heartbeat_task is not None and not self._heartbeat_task.done():
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
        self._heartbeat_task = None

        active_items = list(self._active_tasks.items())
        for job_id, task in active_items:
            event = self._cancel_events.get(job_id)
            if event is not None:
                event.set()
            if not task.done():
                task.cancel()

        for _, task in active_items:
            try:
                await task
            except asyncio.CancelledError:
                pass

        self._active_tasks.clear()
        self._cancel_events.clear()

        rpc_tasks = list(self._rpc_tasks)
        for task in rpc_tasks:
            if not task.done():
                task.cancel()
        for task in rpc_tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._rpc_tasks.clear()

    def _next_backoff_delay(self, current_delay: float) -> float:
        base = max(0.1, float(self.settings.reconnect_base_delay_seconds))
        cap = max(base, float(self.settings.reconnect_max_delay_seconds))
        return min(cap, max(base, current_delay * 2.0))

    async def _sleep_with_jitter(self, delay: float) -> None:
        cap = max(0.1, float(self.settings.reconnect_max_delay_seconds))
        jittered = min(cap, delay * random.uniform(0.85, 1.15))
        try:
            await asyncio.wait_for(self._stop_event.wait(), timeout=jittered)
        except TimeoutError:
            pass

    def request_stop(self) -> None:
        """Signal the reconnect loop and active tasks to shut down gracefully."""
        self._stop_event.set()

    async def stop(self) -> None:
        """Gracefully cancel active tasks, close the WebSocket, and stop heartbeats."""
        self._stop_event.set()
        ws = self._current_ws
        self._current_ws = None
        await self._cancel_background_tasks()
        if ws is not None:
            try:
                await ws.close()
            except (WebSocketException, OSError) as exc:
                logger.debug(
                    "Ignoring error while closing WebSocket: %s",
                    redact_secrets(str(exc), extra_secrets=self._collect_extra_secrets()),
                )

    async def run(self) -> None:
        """Connect outbound to the backend WebSocket and reconnect until stopped."""
        if not self.settings.is_agent_token_configured:
            raise ValueError(
                "LOCAL_AGENT_TOKEN is not configured. Set LOCAL_AGENT_TOKEN in root .env or "
                "local-agent/.env to match the backend before starting the local agent."
            )

        ws_url = self.settings.ws_endpoint_url
        headers = {"X-Agent-Token": self.settings.agent_token}
        delay = max(0.1, float(self.settings.reconnect_base_delay_seconds))

        try:
            while not self._stop_event.is_set():
                try:
                    logger.info("Connecting outbound to backend WebSocket at %s", ws_url)
                    async with self._connect_fn(ws_url, additional_headers=headers) as ws:
                        self._current_ws = ws
                        delay = max(0.1, float(self.settings.reconnect_base_delay_seconds))

                        await self._send_json(ws, self._build_register_payload())
                        self._heartbeat_task = asyncio.create_task(
                            self._heartbeat_loop(ws),
                            name="mcp-agent-heartbeat",
                        )

                        async for raw_message in ws:
                            if self._stop_event.is_set():
                                break
                            await self._handle_message(ws, raw_message)
                except asyncio.CancelledError:
                    self._stop_event.set()
                    raise
                except ConnectionClosed as exc:
                    safe_reason = redact_secrets(
                        str(exc), extra_secrets=self._collect_extra_secrets()
                    )
                    logger.warning("Backend WebSocket connection closed: %s", safe_reason)
                except (OSError, WebSocketException, TimeoutError) as exc:
                    safe_error = redact_secrets(
                        str(exc), extra_secrets=self._collect_extra_secrets()
                    )
                    logger.warning("WebSocket connection error: %s", safe_error)
                except Exception as exc:  # noqa: BLE001 - keep reconnect loop alive on transport faults
                    safe_error = redact_secrets(
                        str(exc), extra_secrets=self._collect_extra_secrets()
                    )
                    logger.warning("Unexpected WebSocket error: %s", safe_error)
                finally:
                    self._current_ws = None
                    if self._heartbeat_task is not None and not self._heartbeat_task.done():
                        self._heartbeat_task.cancel()
                        try:
                            await self._heartbeat_task
                        except asyncio.CancelledError:
                            pass
                    self._heartbeat_task = None

                if self._stop_event.is_set():
                    break

                logger.info("Reconnecting in ~%.1fs...", delay)
                await self._sleep_with_jitter(delay)
                delay = self._next_backoff_delay(delay)
        finally:
            await self.stop()
