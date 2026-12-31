"""Official MCP SDK client lifecycle: health checks, reconnects, and tool discovery."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import re
import time
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession
from mcp.client import streamable_http as mcp_streamable_http
from mcp.client.sse import sse_client
from mcp.client.stdio import StdioServerParameters, stdio_client

from local_agent.config_management.credentials import CredentialStore
from local_agent.core.redaction import redact_payload, redact_secrets
from local_agent.setup_execution.base import (
    InstallationValidationError,
    reject_shell_metacharacters,
)

logger = logging.getLogger(__name__)

ConnectionStatus = Literal["connected", "disconnected", "unhealthy"]
TransportType = Literal["stdio", "streamable-http", "sse"]

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_ENV_VAR_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_HOSTNAME_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_BLOCKED_METADATA_HOSTS: frozenset[str] = frozenset(
    {
        "169.254.169.254",
        "fd00:ec2::254",
        "metadata.google.internal",
        "metadata.goog",
        "localhost",
    }
)
_BLOCKED_HOST_SUFFIXES: tuple[str, ...] = (".local", ".internal", ".localhost")
_MAX_URL_LENGTH = 500
_MAX_TOOL_NAME_LEN = 256
_MAX_TOOL_DESC_LEN = 2000
_MAX_SCHEMA_DEPTH = 16
_MAX_SCHEMA_NODES = 500


@dataclass(slots=True)
class ResolvedServerSpec:
    """Validated in-memory connection parameters for an MCP server."""

    server_id: str
    transport: TransportType
    command: str | None = None
    args: list[str] = field(default_factory=list)
    cwd: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    url: str | None = None
    headers: dict[str, str] = field(default_factory=dict)
    extra_secrets: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ServerConnectionState:
    """Runtime connection state tracked per registered MCP server."""

    server_id: str
    installation_id: str | None = None
    connection_status: ConnectionStatus = "disconnected"
    initialized_ok: bool = False
    transport: str = "stdio"
    last_checked_at: str | None = None
    last_healthy_at: str | None = None
    error_message: str | None = None
    server_meta: dict[str, Any] = field(default_factory=dict)
    plan_data: dict[str, Any] = field(default_factory=dict)
    user_config: dict[str, Any] = field(default_factory=dict)
    target_client: str = "vscode"


SessionFactory = Callable[
    [ResolvedServerSpec, float],
    AbstractAsyncContextManager[Any],
]


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _strip_control_chars(text: str, *, max_len: int | None = None) -> str:
    cleaned = _CONTROL_CHAR_RE.sub(" ", text).strip()
    if max_len is not None and len(cleaned) > max_len:
        return cleaned[:max_len]
    return cleaned


def _is_blocked_ip(addr: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or not addr.is_global
    ):
        return True
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return _is_blocked_ip(addr.ipv4_mapped)
    return False


def _is_public_hostname(hostname: str) -> bool:
    lower = hostname.strip().lower().rstrip(".")
    if not lower or lower in _BLOCKED_METADATA_HOSTS:
        return False
    if any(lower.endswith(suffix) for suffix in _BLOCKED_HOST_SUFFIXES):
        return False

    try:
        ip = ipaddress.ip_address(lower)
    except ValueError:
        ip = None

    if ip is not None:
        return not _is_blocked_ip(ip)

    if "." not in lower or ".." in lower:
        return False
    labels = lower.split(".")
    if labels[-1].isdigit():
        return False
    return all(_HOSTNAME_LABEL_RE.fullmatch(label) for label in labels)


def _validate_remote_url(raw_url: Any) -> str:
    if not isinstance(raw_url, str):
        raise InstallationValidationError("Remote MCP server URL must be a string.")
    candidate = raw_url.strip()
    if not candidate or len(candidate) > _MAX_URL_LENGTH:
        raise InstallationValidationError("Remote MCP server URL is empty or exceeds max length.")
    if _CONTROL_CHAR_RE.search(candidate) or any(ch.isspace() for ch in candidate):
        raise InstallationValidationError("Remote MCP server URL contains invalid whitespace or control characters.")
    try:
        parsed = urlsplit(candidate)
        _ = parsed.port
    except ValueError as exc:
        raise InstallationValidationError("Remote MCP server URL is malformed.") from exc
    if parsed.scheme.lower() not in {"http", "https"}:
        raise InstallationValidationError("Remote MCP server URL must use http:// or https://.")
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise InstallationValidationError("Remote MCP server URL must not contain embedded credentials.")
    if not parsed.hostname or not _is_public_hostname(parsed.hostname):
        raise InstallationValidationError("Remote MCP server URL failed SSRF host validation.")
    return candidate


def _sanitize_schema_value(
    value: Any,
    *,
    depth: int = 0,
    budget: list[int] | None = None,
) -> Any:
    """Sanitize untrusted JSON schema structures, bounding depth and node count."""
    if budget is None:
        budget = [0]
    budget[0] += 1
    if budget[0] > _MAX_SCHEMA_NODES:
        return None
    if depth > _MAX_SCHEMA_DEPTH:
        return None

    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return _strip_control_chars(value, max_len=_MAX_TOOL_DESC_LEN)
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for raw_k, raw_v in value.items():
            if budget[0] >= _MAX_SCHEMA_NODES:
                break
            clean_k = _strip_control_chars(str(raw_k), max_len=256)
            if not clean_k:
                continue
            out[clean_k] = _sanitize_schema_value(raw_v, depth=depth + 1, budget=budget)
        return out
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        out_list: list[Any] = []
        for item in value:
            if budget[0] >= _MAX_SCHEMA_NODES:
                break
            out_list.append(_sanitize_schema_value(item, depth=depth + 1, budget=budget))
        return out_list
    return _strip_control_chars(str(value), max_len=_MAX_TOOL_DESC_LEN)


def _extract_input_schema(tool: Any) -> dict[str, Any]:
    raw_schema = getattr(tool, "inputSchema", None)
    if raw_schema is None:
        raw_schema = getattr(tool, "input_schema", None)
    if raw_schema is None:
        return {"type": "object", "properties": {}}
    if hasattr(raw_schema, "model_dump"):
        raw_schema = raw_schema.model_dump()
    elif hasattr(raw_schema, "dict"):
        raw_schema = raw_schema.dict()
    if not isinstance(raw_schema, Mapping):
        return {"type": "object", "properties": {}}
    sanitized = _sanitize_schema_value(dict(raw_schema))
    return sanitized if isinstance(sanitized, dict) else {"type": "object", "properties": {}}


def _matches_json_type(value: Any, expected_type: str) -> bool:
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected_type == "boolean":
        return isinstance(value, bool)
    if expected_type == "array":
        return isinstance(value, list)
    if expected_type == "object":
        return isinstance(value, dict)
    if expected_type == "null":
        return value is None
    return True


def _validate_tool_arguments(
    arguments: Mapping[str, Any] | None,
    input_schema: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate tool arguments against basic required keys and property types."""
    if arguments is None:
        args_dict: dict[str, Any] = {}
    elif isinstance(arguments, Mapping):
        args_dict = dict(arguments)
    else:
        raise ValueError("Tool arguments must be a JSON object.")

    required = input_schema.get("required")
    if isinstance(required, Sequence) and not isinstance(required, (str, bytes)):
        for req_key in required:
            if isinstance(req_key, str) and req_key not in args_dict:
                raise ValueError(f"Missing required argument: '{req_key}'.")

    properties = input_schema.get("properties")
    if isinstance(properties, Mapping):
        for key, val in args_dict.items():
            prop_schema = properties.get(key)
            if not isinstance(prop_schema, Mapping):
                continue
            expected = prop_schema.get("type")
            if isinstance(expected, str):
                if not _matches_json_type(val, expected):
                    raise ValueError(f"Argument '{key}' must be of type {expected}.")
            elif isinstance(expected, Sequence) and not isinstance(expected, (str, bytes)):
                type_names = [t for t in expected if isinstance(t, str)]
                if type_names and not any(_matches_json_type(val, t) for t in type_names):
                    raise ValueError(f"Argument '{key}' must be one of types {type_names}.")

    return args_dict


def _classify_connection_error(exc: BaseException) -> ConnectionStatus:
    if isinstance(
        exc,
        (
            FileNotFoundError,
            ConnectionRefusedError,
            httpx.ConnectError,
            httpx.ConnectTimeout,
        ),
    ):
        return "disconnected"
    if isinstance(exc, OSError) and getattr(exc, "errno", None) in {2, 61, 111, 10061}:
        return "disconnected"
    return "unhealthy"


@asynccontextmanager
async def _default_session_factory(
    spec: ResolvedServerSpec,
    timeout: float,
) -> AsyncIterator[ClientSession]:
    """Open an official MCP SDK transport and yield an uninitialized ClientSession."""
    if spec.transport == "stdio":
        if not spec.command:
            raise InstallationValidationError("stdio MCP server is missing a command.")
        params = StdioServerParameters(
            command=spec.command,
            args=spec.args,
            env=spec.env or None,
            cwd=spec.cwd,
        )
        async with (
            stdio_client(params) as (read_stream, write_stream),
            ClientSession(read_stream, write_stream) as session,
        ):
            yield session
        return

    if not spec.url:
        raise InstallationValidationError("Remote MCP server is missing an endpoint URL.")

    if spec.transport == "sse":
        async with (
            sse_client(
                spec.url,
                headers=spec.headers or None,
                timeout=timeout,
            ) as (read_stream, write_stream),
            ClientSession(read_stream, write_stream) as session,
        ):
            yield session
        return

    streamable_fn = getattr(mcp_streamable_http, "streamable_http_client", None) or getattr(
        mcp_streamable_http, "streamablehttp_client", None
    )
    if streamable_fn is None:
        raise RuntimeError("Installed mcp SDK does not provide a streamable HTTP client.")

    async with (
        httpx.AsyncClient(headers=spec.headers or None, timeout=timeout) as http_client,
        streamable_fn(spec.url, http_client=http_client) as streams,
        ClientSession(streams[0], streams[1]) as session,
    ):
        yield session


class MCPConnectionManager:
    """Manages per-server MCP ClientSession health checks, reconnects, and tool discovery."""

    def __init__(
        self,
        credential_store: CredentialStore | None = None,
        *,
        connect_timeout_seconds: float = 15.0,
        session_factory: SessionFactory | None = None,
    ) -> None:
        self._credential_store = credential_store or CredentialStore()
        self._connect_timeout_seconds = max(1.0, float(connect_timeout_seconds))
        self._session_factory: SessionFactory = session_factory or _default_session_factory
        self._server_locks: dict[str, asyncio.Lock] = {}
        self._states: dict[str, ServerConnectionState] = {}

    def _get_lock(self, server_id: str) -> asyncio.Lock:
        lock = self._server_locks.get(server_id)
        if lock is None:
            lock = asyncio.Lock()
            self._server_locks[server_id] = lock
        return lock

    def register_server(
        self,
        server_id: str,
        *,
        installation_id: str | None = None,
        plan_data: Mapping[str, Any] | None = None,
        user_config: Mapping[str, Any] | None = None,
        server_meta: Mapping[str, Any] | None = None,
        target_client: str | None = None,
    ) -> ServerConnectionState:
        """Register or update metadata for a tracked MCP server."""
        existing = self._states.get(server_id)
        if existing is None:
            state = ServerConnectionState(
                server_id=server_id,
                installation_id=installation_id,
                plan_data=dict(plan_data or {}),
                user_config=dict(user_config or {}),
                server_meta=dict(server_meta or {}),
                target_client=target_client or "vscode",
            )
            self._states[server_id] = state
            return state

        if installation_id is not None:
            existing.installation_id = installation_id
        if plan_data is not None:
            existing.plan_data = dict(plan_data)
        if user_config is not None:
            existing.user_config = dict(user_config)
        if server_meta is not None:
            existing.server_meta = dict(server_meta)
        if target_client is not None:
            existing.target_client = target_client
        return existing

    def get_state(self, server_id: str) -> ServerConnectionState | None:
        return self._states.get(server_id)

    def list_states(self) -> list[ServerConnectionState]:
        return list(self._states.values())

    def remove_server(self, server_id: str) -> None:
        self._states.pop(server_id, None)

    def _collect_env_var_names(self, state: ServerConnectionState) -> list[str]:
        names: list[str] = []
        seen: set[str] = set()
        for source in (state.plan_data, state.server_meta):
            for field_name in ("required_env_vars", "env_vars"):
                items = source.get(field_name)
                if not isinstance(items, Sequence) or isinstance(items, (str, bytes)):
                    continue
                for item in items:
                    if isinstance(item, Mapping):
                        raw = item.get("name")
                    elif isinstance(item, str):
                        raw = item
                    else:
                        continue
                    if isinstance(raw, str):
                        cleaned = raw.strip()
                        if cleaned and _ENV_VAR_NAME_RE.match(cleaned) and cleaned not in seen:
                            seen.add(cleaned)
                            names.append(cleaned)
        return names

    def _resolve_server_spec(self, state: ServerConnectionState) -> ResolvedServerSpec:
        meta = state.server_meta
        plan = state.plan_data
        cfg = state.user_config

        raw_transport = (
            meta.get("transport")
            or cfg.get("transport")
            or plan.get("transport")
            or ("remote" if str(plan.get("installation_method", "")).lower() == "remote" else "stdio")
        )
        transport_norm = str(raw_transport).strip().lower()
        if transport_norm in {"remote", "http", "streamable_http", "streamable-http"}:
            transport: TransportType = "streamable-http"
        elif transport_norm == "sse":
            transport = "sse"
        else:
            transport = "stdio"

        extra_secrets: list[str] = []
        env_var_names = self._collect_env_var_names(state)
        server_key = str(
            plan.get("server_identifier")
            or plan.get("server_key")
            or meta.get("server_key")
            or state.server_id
        )

        secret_env: dict[str, str] = {}
        for var_name in env_var_names:
            val = self._credential_store.get_secret(server_key, var_name)
            if val is None and server_key != state.server_id:
                val = self._credential_store.get_secret(state.server_id, var_name)
            if val:
                secret_env[var_name] = val
                extra_secrets.append(val)

        if transport in {"streamable-http", "sse"}:
            raw_url = (
                meta.get("url")
                or meta.get("endpoint_url")
                or cfg.get("endpoint_url")
                or cfg.get("url")
                or plan.get("endpoint_url")
                or plan.get("installation_target")
            )
            clean_url = _validate_remote_url(raw_url)
            headers: dict[str, str] = {}
            raw_headers = meta.get("headers") or cfg.get("headers")
            if isinstance(raw_headers, Mapping):
                for k, v in raw_headers.items():
                    if isinstance(k, str) and isinstance(v, str) and not _CONTROL_CHAR_RE.search(v):
                        headers[k.strip()] = v

            auth_token = (
                secret_env.get("AUTHORIZATION")
                or secret_env.get("BEARER_TOKEN")
                or secret_env.get("API_KEY")
                or secret_env.get("ACCESS_TOKEN")
                or next(iter(secret_env.values()), None)
            )
            if auth_token and "Authorization" not in headers and "authorization" not in headers:
                if auth_token.lower().startswith("bearer "):
                    headers["Authorization"] = auth_token
                else:
                    headers["Authorization"] = f"Bearer {auth_token}"

            return ResolvedServerSpec(
                server_id=state.server_id,
                transport=transport,
                url=clean_url,
                headers=headers,
                extra_secrets=extra_secrets,
            )

        raw_cmd = meta.get("command") or cfg.get("command") or plan.get("command")
        if not isinstance(raw_cmd, str) or not raw_cmd.strip():
            raise InstallationValidationError("stdio MCP server is missing a valid command.")
        command = reject_shell_metacharacters(raw_cmd.strip(), field_name="command")

        raw_args = meta.get("args")
        if raw_args is None:
            raw_args = cfg.get("args")
        if raw_args is None:
            raw_args = plan.get("args") or []
        if not isinstance(raw_args, Sequence) or isinstance(raw_args, (str, bytes)):
            raise InstallationValidationError("stdio MCP server args must be a list of strings.")
        args: list[str] = []
        for idx, item in enumerate(raw_args):
            if not isinstance(item, str):
                raise InstallationValidationError(f"args[{idx}] must be a string.")
            args.append(reject_shell_metacharacters(item, field_name=f"args[{idx}]"))

        raw_cwd = meta.get("cwd") or plan.get("cwd")
        cwd: str | None = None
        if isinstance(raw_cwd, str) and raw_cwd.strip():
            cwd = str(Path(reject_shell_metacharacters(raw_cwd.strip(), field_name="cwd")))

        merged_env = dict(os.environ)
        raw_user_env = cfg.get("env")
        if isinstance(raw_user_env, Mapping):
            for k, v in raw_user_env.items():
                if isinstance(k, str) and _ENV_VAR_NAME_RE.match(k.strip()) and v is not None:
                    merged_env[k.strip()] = str(v)
        raw_meta_env = meta.get("env")
        if isinstance(raw_meta_env, Mapping):
            for k, v in raw_meta_env.items():
                if isinstance(k, str) and _ENV_VAR_NAME_RE.match(k.strip()) and v is not None:
                    merged_env[k.strip()] = str(v)
        merged_env.update(secret_env)

        return ResolvedServerSpec(
            server_id=state.server_id,
            transport="stdio",
            command=command,
            args=args,
            cwd=cwd,
            env=merged_env,
            extra_secrets=extra_secrets,
        )

    async def _check_health_unlocked(
        self,
        server_id: str,
        *,
        installation_id: str | None = None,
        plan_data: Mapping[str, Any] | None = None,
        user_config: Mapping[str, Any] | None = None,
        server_meta: Mapping[str, Any] | None = None,
        target_client: str | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        state = self.register_server(
            server_id,
            installation_id=installation_id,
            plan_data=plan_data,
            user_config=user_config,
            server_meta=server_meta,
            target_client=target_client,
        )
        effective_timeout = float(timeout) if timeout is not None else self._connect_timeout_seconds
        checked_at = _utc_now_iso()
        start = time.monotonic()
        extra_secrets: list[str] = []

        try:
            spec = self._resolve_server_spec(state)
            extra_secrets = spec.extra_secrets
            state.transport = spec.transport

            async with self._session_factory(spec, effective_timeout) as session:
                init_result = await asyncio.wait_for(
                    session.initialize(),
                    timeout=effective_timeout,
                )

            latency_ms = round((time.monotonic() - start) * 1000.0, 2)
            state.connection_status = "connected"
            state.initialized_ok = True
            state.last_checked_at = checked_at
            state.last_healthy_at = checked_at
            state.error_message = None

            server_info = getattr(init_result, "serverInfo", None)
            protocol_version = getattr(init_result, "protocolVersion", None)
            return {
                "server_id": state.server_id,
                "installation_id": state.installation_id,
                "connection_status": "connected",
                "initialized_ok": True,
                "transport": state.transport,
                "latency_ms": latency_ms,
                "last_checked_at": state.last_checked_at,
                "last_healthy_at": state.last_healthy_at,
                "error_message": None,
                "protocol_version": str(protocol_version) if protocol_version else None,
                "server_name": getattr(server_info, "name", None) if server_info else None,
            }
        except Exception as exc:  # noqa: BLE001 - classify all transport/handshake faults
            latency_ms = round((time.monotonic() - start) * 1000.0, 2)
            status = _classify_connection_error(exc)
            safe_error = redact_secrets(
                str(exc) or type(exc).__name__,
                extra_secrets=extra_secrets,
            )
            state.connection_status = status
            state.initialized_ok = False
            state.last_checked_at = checked_at
            state.error_message = safe_error
            return {
                "server_id": state.server_id,
                "installation_id": state.installation_id,
                "connection_status": status,
                "initialized_ok": False,
                "transport": state.transport,
                "latency_ms": latency_ms,
                "last_checked_at": state.last_checked_at,
                "last_healthy_at": state.last_healthy_at,
                "error_message": safe_error,
            }

    async def check_health(
        self,
        server_id: str,
        *,
        installation_id: str | None = None,
        plan_data: Mapping[str, Any] | None = None,
        user_config: Mapping[str, Any] | None = None,
        server_meta: Mapping[str, Any] | None = None,
        target_client: str | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Run an official MCP initialize handshake under the per-server lock."""
        async with self._get_lock(server_id):
            return await self._check_health_unlocked(
                server_id,
                installation_id=installation_id,
                plan_data=plan_data,
                user_config=user_config,
                server_meta=server_meta,
                target_client=target_client,
                timeout=timeout,
            )

    async def reconnect(
        self,
        server_id: str,
        *,
        installation_id: str | None = None,
        plan_data: Mapping[str, Any] | None = None,
        user_config: Mapping[str, Any] | None = None,
        server_meta: Mapping[str, Any] | None = None,
        target_client: str | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Clear stale connection state and perform a fresh MCP handshake."""
        async with self._get_lock(server_id):
            state = self._states.get(server_id)
            if state is not None:
                state.initialized_ok = False
                state.error_message = None
            return await self._check_health_unlocked(
                server_id,
                installation_id=installation_id,
                plan_data=plan_data,
                user_config=user_config,
                server_meta=server_meta,
                target_client=target_client,
                timeout=timeout,
            )

    async def discover_tools(
        self,
        server_id: str,
        *,
        installation_id: str | None = None,
        plan_data: Mapping[str, Any] | None = None,
        user_config: Mapping[str, Any] | None = None,
        server_meta: Mapping[str, Any] | None = None,
        target_client: str | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Initialize an MCP session and discover tools without executing any tool."""
        async with self._get_lock(server_id):
            state = self.register_server(
                server_id,
                installation_id=installation_id,
                plan_data=plan_data,
                user_config=user_config,
                server_meta=server_meta,
                target_client=target_client,
            )
            effective_timeout = (
                float(timeout) if timeout is not None else self._connect_timeout_seconds
            )
            checked_at = _utc_now_iso()
            extra_secrets: list[str] = []

            try:
                spec = self._resolve_server_spec(state)
                extra_secrets = spec.extra_secrets
                state.transport = spec.transport

                async with self._session_factory(spec, effective_timeout) as session:
                    await asyncio.wait_for(session.initialize(), timeout=effective_timeout)
                    list_result = await asyncio.wait_for(
                        session.list_tools(),
                        timeout=effective_timeout,
                    )

                raw_tools = getattr(list_result, "tools", None)
                if raw_tools is None and isinstance(list_result, Sequence):
                    raw_tools = list_result
                if raw_tools is None:
                    raw_tools = []

                sanitized_tools: list[dict[str, Any]] = []
                for tool in raw_tools:
                    raw_name = getattr(tool, "name", "")
                    tool_name = _strip_control_chars(str(raw_name), max_len=_MAX_TOOL_NAME_LEN)
                    if not tool_name:
                        continue
                    raw_desc = getattr(tool, "description", "") or ""
                    description = _strip_control_chars(
                        str(raw_desc), max_len=_MAX_TOOL_DESC_LEN
                    )
                    input_schema = _extract_input_schema(tool)
                    sanitized_tools.append(
                        {
                            "tool_name": tool_name,
                            "description": description,
                            "inputSchema": input_schema,
                        }
                    )

                state.connection_status = "connected"
                state.initialized_ok = True
                state.last_checked_at = checked_at
                state.last_healthy_at = checked_at
                state.error_message = None

                return {
                    "server_id": state.server_id,
                    "installation_id": state.installation_id,
                    "success": True,
                    "connection_status": "connected",
                    "tools": sanitized_tools,
                    "error_message": None,
                    "discovered_at": checked_at,
                }
            except Exception as exc:  # noqa: BLE001 - return sanitized error payload
                status = _classify_connection_error(exc)
                safe_error = redact_secrets(
                    str(exc) or type(exc).__name__,
                    extra_secrets=extra_secrets,
                )
                state.connection_status = status
                state.initialized_ok = False
                state.last_checked_at = checked_at
                state.error_message = safe_error

                return {
                    "server_id": state.server_id,
                    "installation_id": state.installation_id,
                    "success": False,
                    "connection_status": status,
                    "tools": [],
                    "error_message": safe_error,
                    "discovered_at": checked_at,
                }

    async def call_tool(
        self,
        server_id: str,
        tool_name: str,
        arguments: Mapping[str, Any] | None = None,
        *,
        installation_id: str | None = None,
        plan_data: Mapping[str, Any] | None = None,
        user_config: Mapping[str, Any] | None = None,
        server_meta: Mapping[str, Any] | None = None,
        target_client: str | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Execute a specific tool on a connected MCP server after allowlist and schema validation."""
        async with self._get_lock(server_id):
            state = self.register_server(
                server_id,
                installation_id=installation_id,
                plan_data=plan_data,
                user_config=user_config,
                server_meta=server_meta,
                target_client=target_client,
            )
            effective_timeout = (
                float(timeout) if timeout is not None else self._connect_timeout_seconds
            )
            executed_at = _utc_now_iso()
            start = time.monotonic()
            extra_secrets: list[str] = []

            try:
                spec = self._resolve_server_spec(state)
                extra_secrets = spec.extra_secrets
                state.transport = spec.transport

                async with self._session_factory(spec, effective_timeout) as session:
                    await asyncio.wait_for(session.initialize(), timeout=effective_timeout)
                    list_result = await asyncio.wait_for(
                        session.list_tools(),
                        timeout=effective_timeout,
                    )

                    raw_tools = getattr(list_result, "tools", None)
                    if raw_tools is None and isinstance(list_result, Sequence):
                        raw_tools = list_result
                    if raw_tools is None:
                        raw_tools = []

                    matched_tool = None
                    for tool in raw_tools:
                        if str(getattr(tool, "name", "")).strip() == tool_name:
                            matched_tool = tool
                            break

                    if matched_tool is None:
                        latency_ms = round((time.monotonic() - start) * 1000.0, 2)
                        state.connection_status = "connected"
                        state.initialized_ok = True
                        state.last_checked_at = executed_at
                        state.last_healthy_at = executed_at
                        state.error_message = None
                        return {
                            "server_id": state.server_id,
                            "tool_name": tool_name,
                            "success": False,
                            "is_error": True,
                            "text_output": "",
                            "structured_content": {},
                            "latency_ms": latency_ms,
                            "error_message": (
                                f"Tool '{tool_name}' is not registered on the connected MCP server."
                            ),
                            "executed_at": executed_at,
                        }

                    input_schema = _extract_input_schema(matched_tool)
                    try:
                        validated_args = _validate_tool_arguments(arguments, input_schema)
                    except ValueError as val_exc:
                        latency_ms = round((time.monotonic() - start) * 1000.0, 2)
                        return {
                            "server_id": state.server_id,
                            "tool_name": tool_name,
                            "success": False,
                            "is_error": True,
                            "text_output": "",
                            "structured_content": {},
                            "latency_ms": latency_ms,
                            "error_message": redact_secrets(
                                str(val_exc), extra_secrets=extra_secrets
                            ),
                            "executed_at": executed_at,
                        }

                    call_res = await asyncio.wait_for(
                        session.call_tool(tool_name, validated_args),
                        timeout=effective_timeout,
                    )

                latency_ms = round((time.monotonic() - start) * 1000.0, 2)
                state.connection_status = "connected"
                state.initialized_ok = True
                state.last_checked_at = executed_at
                state.last_healthy_at = executed_at
                state.error_message = None

                raw_content = getattr(call_res, "content", None) or []
                text_parts: list[str] = []
                non_text_blocks: list[Any] = []
                for item in raw_content:
                    text_val = getattr(item, "text", None)
                    if isinstance(text_val, str):
                        cleaned = redact_secrets(
                            _strip_control_chars(text_val),
                            extra_secrets=extra_secrets,
                        )
                        if cleaned:
                            text_parts.append(cleaned)
                    else:
                        if hasattr(item, "model_dump"):
                            dumped = item.model_dump()
                        elif hasattr(item, "dict"):
                            dumped = item.dict()
                        elif isinstance(item, Mapping):
                            dumped = dict(item)
                        else:
                            dumped = {"value": str(item)}
                        non_text_blocks.append(dumped)

                sanitized_text = "\n".join(text_parts)

                raw_structured = getattr(call_res, "structuredContent", None)
                if raw_structured is None:
                    raw_structured = getattr(call_res, "structured_content", None)
                if isinstance(raw_structured, Mapping):
                    structured_obj: dict[str, Any] = dict(raw_structured)
                elif raw_structured is not None:
                    structured_obj = {"result": raw_structured}
                else:
                    structured_obj = {}

                if non_text_blocks:
                    structured_obj["blocks"] = non_text_blocks

                sanitized_structured = _sanitize_schema_value(structured_obj)
                if not isinstance(sanitized_structured, dict):
                    sanitized_structured = {}
                sanitized_structured = redact_payload(
                    sanitized_structured, extra_secrets=extra_secrets
                )

                is_error = bool(getattr(call_res, "isError", False))
                return {
                    "server_id": state.server_id,
                    "tool_name": tool_name,
                    "success": not is_error,
                    "is_error": is_error,
                    "text_output": sanitized_text,
                    "structured_content": sanitized_structured,
                    "latency_ms": latency_ms,
                    "error_message": sanitized_text if is_error else None,
                    "executed_at": executed_at,
                }
            except Exception as exc:  # noqa: BLE001 - classify and redact any tool/transport fault
                latency_ms = round((time.monotonic() - start) * 1000.0, 2)
                status = _classify_connection_error(exc)
                safe_error = redact_secrets(
                    str(exc) or type(exc).__name__,
                    extra_secrets=extra_secrets,
                )
                state.connection_status = status
                state.initialized_ok = False
                state.last_checked_at = executed_at
                state.error_message = safe_error

                return {
                    "server_id": state.server_id,
                    "tool_name": tool_name,
                    "success": False,
                    "is_error": True,
                    "text_output": "",
                    "structured_content": {},
                    "latency_ms": latency_ms,
                    "error_message": safe_error,
                    "executed_at": executed_at,
                }
