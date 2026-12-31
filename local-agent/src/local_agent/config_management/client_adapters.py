"""MCP client configuration adapters, entry builder, and schema validator."""

from __future__ import annotations

import ipaddress
import os
import re
import sys
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_ENV_VAR_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_NPM_PACKAGE_RE = re.compile(r"^(?:@[a-z0-9._-]+/)?[a-z0-9._-]+(?:@[a-zA-Z0-9._-]+)?$")
_PY_MODULE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$")
_DOCKER_IMAGE_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._/:@-]{0,254}$")
_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_SECRET_KEY_HINT_RE = re.compile(
    r"(?:^|_)(?:token|secret|password|passwd|api_?key|credential|private_?key|auth|bearer|pat)(?:$|_)",
    re.IGNORECASE,
)
_SECRET_VALUE_PREFIXES = (
    "ghp_",
    "gho_",
    "ghu_",
    "ghs_",
    "ghr_",
    "github_pat_",
    "sk-",
    "gsk_",
    "xoxb-",
    "xoxp-",
    "xoxa-",
    "AKIA",
    "AIza",
)
_MAX_URL_LENGTH = 500
_VALID_REMOTE_TYPES = {"http", "sse", "streamable-http"}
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


def _is_safe_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value) and not _CONTROL_CHAR_RE.search(value)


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
    if not lower:
        return False
    if lower in _BLOCKED_METADATA_HOSTS:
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


def _is_valid_http_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    candidate = value.strip()
    if not candidate or len(candidate) > _MAX_URL_LENGTH:
        return False
    if _CONTROL_CHAR_RE.search(candidate) or any(ch.isspace() for ch in candidate):
        return False
    try:
        parsed = urlsplit(candidate)
        _ = parsed.port
    except ValueError:
        return False
    if parsed.scheme.lower() not in {"http", "https"}:
        return False
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        return False
    if not parsed.hostname:
        return False
    return _is_public_hostname(parsed.hostname)


def _looks_like_secret_key(key: str) -> bool:
    return bool(_SECRET_KEY_HINT_RE.search(key))


def _looks_like_secret_value(value: str) -> bool:
    stripped = value.strip()
    return any(stripped.startswith(prefix) for prefix in _SECRET_VALUE_PREFIXES)


def _dedupe_env_var_names(env_var_names: Sequence[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw in env_var_names:
        if not isinstance(raw, str):
            continue
        name = raw.strip()
        if not name or not _ENV_VAR_NAME_RE.match(name) or name in seen:
            continue
        seen.add(name)
        result.append(name)
    return result


def _collect_secret_keys(plan_data: Mapping[str, Any], env_var_names: Sequence[str]) -> set[str]:
    secret_keys = {name.upper() for name in env_var_names}
    for field_name in ("required_env_vars", "env_vars"):
        items = plan_data.get(field_name)
        if not isinstance(items, Sequence) or isinstance(items, (str, bytes)):
            continue
        for item in items:
            if not isinstance(item, Mapping):
                continue
            name = item.get("name")
            if isinstance(name, str) and item.get("is_secret", True):
                secret_keys.add(name.strip().upper())

    config_fields = plan_data.get("configuration_fields")
    if isinstance(config_fields, Sequence) and not isinstance(config_fields, (str, bytes)):
        for field in config_fields:
            if not isinstance(field, Mapping):
                continue
            key = field.get("key")
            if isinstance(key, str) and field.get("is_secret", False):
                secret_keys.add(key.strip().upper())

    return secret_keys


def _extract_safe_extra_args(
    install_result: Mapping[str, Any],
    user_config: Mapping[str, Any],
    secret_values: set[str],
) -> list[str]:
    raw_args = install_result.get("args")
    if raw_args is None:
        raw_args = user_config.get("args")
    if raw_args is None:
        return []
    if not isinstance(raw_args, list):
        raise TypeError("Configuration 'args' must be a list of strings.")
    safe_args: list[str] = []
    for item in raw_args:
        if not _is_safe_string(item):
            raise ValueError("All command arguments must be non-empty safe strings.")
        if item in secret_values or _looks_like_secret_value(item):
            raise ValueError("Refusing to embed secret-like value inside command arguments.")
        safe_args.append(item)
    return safe_args


def _extract_secret_values(
    user_config: Mapping[str, Any],
    secret_keys: set[str],
) -> set[str]:
    values: set[str] = set()
    for container in (user_config, user_config.get("env") if isinstance(user_config.get("env"), Mapping) else {}):
        for key, value in container.items():
            if not isinstance(key, str) or not isinstance(value, str):
                continue
            if (key.strip().upper() in secret_keys or _looks_like_secret_key(key)) and value.strip():
                values.add(value)
    return values


def _build_env_block(
    env_var_names: list[str],
    user_config: Mapping[str, Any],
    secret_keys: set[str],
    *,
    client_id: str,
    include_secret_placeholders: bool = True,
) -> dict[str, str]:
    env_block: dict[str, str] = {}
    placeholder_fmt = "${env:%s}" if client_id == "vscode" else "<%s>"

    if include_secret_placeholders:
        for name in env_var_names:
            env_block[name] = placeholder_fmt % name

    raw_user_env = user_config.get("env")
    if isinstance(raw_user_env, Mapping):
        for raw_key, raw_value in raw_user_env.items():
            if not isinstance(raw_key, str):
                continue
            key = raw_key.strip()
            if not _ENV_VAR_NAME_RE.match(key):
                continue
            if key in env_block:
                continue
            if key.upper() in secret_keys or _looks_like_secret_key(key):
                if include_secret_placeholders:
                    env_block[key] = placeholder_fmt % key
                continue
            if isinstance(raw_value, bool):
                env_block[key] = "true" if raw_value else "false"
            elif isinstance(raw_value, (int, float)):
                env_block[key] = str(raw_value)
            elif isinstance(raw_value, str) and not _CONTROL_CHAR_RE.search(raw_value):
                if _looks_like_secret_value(raw_value):
                    if include_secret_placeholders:
                        env_block[key] = placeholder_fmt % key
                else:
                    env_block[key] = raw_value

    return env_block


def derive_server_entry_key(plan_data: Mapping[str, Any]) -> str:
    """Derive a clean, stable JSON entry key from setup plan metadata."""
    for candidate_field in ("server_identifier", "server_key", "server_name", "package_name"):
        raw = plan_data.get(candidate_field)
        if isinstance(raw, str) and raw.strip():
            slug = _SLUG_RE.sub("-", raw.strip()).strip("-._").lower()
            if slug:
                return slug
    return "mcp-server"


def build_server_entry(
    plan_data: Mapping[str, Any],
    install_result: Mapping[str, Any],
    user_config: Mapping[str, Any],
    env_var_names: list[str],
    *,
    client_id: str = "vscode",
) -> dict[str, Any]:
    """Build a validated MCP client server entry without embedding secret values."""
    normalized_client = client_id.strip().lower()
    method = str(
        plan_data.get("installation_method")
        or install_result.get("installation_method")
        or ""
    ).strip().lower()

    clean_env_names = _dedupe_env_var_names(env_var_names)
    secret_keys = _collect_secret_keys(plan_data, clean_env_names)
    secret_values = _extract_secret_values(user_config, secret_keys)

    if method == "remote":
        endpoint_url = (
            install_result.get("endpoint_url")
            or install_result.get("url")
            or user_config.get("endpoint_url")
            or user_config.get("url")
            or plan_data.get("installation_target")
        )
        if not _is_valid_http_url(endpoint_url):
            raise ValueError(
                "Remote MCP server requires a valid public http:// or https:// endpoint URL."
            )
        clean_url = str(endpoint_url).strip()
        if normalized_client == "vscode":
            return {"type": "http", "url": clean_url}
        return {"url": clean_url}

    extra_args = _extract_safe_extra_args(install_result, user_config, secret_values)
    entry: dict[str, Any] = {}
    if normalized_client == "vscode":
        entry["type"] = "stdio"

    if method == "npm":
        entrypoint = (
            install_result.get("entrypoint")
            or install_result.get("entry_point")
            or install_result.get("script_path")
        )
        bin_path = install_result.get("bin_path") or install_result.get("executable")
        package_name = str(
            install_result.get("package_name")
            or plan_data.get("package_name")
            or plan_data.get("installation_target")
            or ""
        ).strip()
        allow_npx = bool(
            install_result.get("allow_npx_fallback")
            or user_config.get("allow_npx_fallback")
        )

        if _is_safe_string(entrypoint):
            entry["command"] = "node"
            entry["args"] = [str(entrypoint), *extra_args]
        elif _is_safe_string(bin_path):
            bin_str = str(bin_path)
            if bin_str.lower().endswith((".js", ".mjs", ".cjs")):
                entry["command"] = "node"
                entry["args"] = [bin_str, *extra_args]
            else:
                entry["command"] = bin_str
                entry["args"] = [*extra_args]
        elif allow_npx and package_name and _NPM_PACKAGE_RE.match(package_name):
            entry["command"] = "npx"
            entry["args"] = ["-y", package_name, *extra_args]
        else:
            raise ValueError(
                "npm MCP server requires an installed entrypoint/script_path "
                "or explicit allow_npx_fallback with a valid package name."
            )

        env_block = _build_env_block(
            clean_env_names,
            user_config,
            secret_keys,
            client_id=normalized_client,
            include_secret_placeholders=True,
        )
        if env_block:
            entry["env"] = env_block
        return entry

    if method == "pypi":
        venv_python = (
            install_result.get("venv_python")
            or install_result.get("python_executable")
            or install_result.get("python_path")
        )
        console_script = (
            install_result.get("console_script")
            or install_result.get("entrypoint")
            or install_result.get("executable")
        )
        module_name = (
            install_result.get("module_name")
            or user_config.get("module_name")
            or plan_data.get("module_name")
        )

        if _is_safe_string(module_name) and _is_safe_string(venv_python):
            mod = str(module_name).strip()
            if not _PY_MODULE_RE.match(mod):
                raise ValueError(f"Invalid Python module name: {mod!r}.")
            entry["command"] = str(venv_python)
            entry["args"] = ["-m", mod, *extra_args]
        elif _is_safe_string(console_script):
            entry["command"] = str(console_script)
            entry["args"] = [*extra_args]
        elif _is_safe_string(venv_python):
            pkg = str(
                install_result.get("package_name")
                or plan_data.get("package_name")
                or plan_data.get("installation_target")
                or ""
            ).strip()
            normalized_mod = pkg.split("==", 1)[0].split(">=", 1)[0].replace("-", "_")
            if not normalized_mod or not _PY_MODULE_RE.match(normalized_mod):
                raise ValueError(
                    "pypi MCP server requires module_name, console_script, or valid package_name."
                )
            entry["command"] = str(venv_python)
            entry["args"] = ["-m", normalized_mod, *extra_args]
        else:
            raise ValueError(
                "pypi MCP server requires venv_python (with module_name/package_name) "
                "or a venv console_script path."
            )

        env_block = _build_env_block(
            clean_env_names,
            user_config,
            secret_keys,
            client_id=normalized_client,
            include_secret_placeholders=True,
        )
        if env_block:
            entry["env"] = env_block
        return entry

    if method == "docker":
        image = str(
            install_result.get("image")
            or plan_data.get("installation_target")
            or plan_data.get("package_name")
            or ""
        ).strip()
        if not image or not _DOCKER_IMAGE_RE.match(image):
            raise ValueError(f"Invalid or missing Docker image reference: {image!r}.")

        docker_args = ["run", "-i", "--rm"]
        for var_name in clean_env_names:
            docker_args.extend(["-e", var_name])
        docker_args.append(image)
        docker_args.extend(extra_args)

        entry["command"] = "docker"
        entry["args"] = docker_args

        # For VS Code, ${env:VAR} safely resolves from host env; for other clients,
        # avoid injecting literal "<VAR>" strings that would overwrite -e passthrough.
        env_block = _build_env_block(
            clean_env_names,
            user_config,
            secret_keys,
            client_id=normalized_client,
            include_secret_placeholders=(normalized_client == "vscode"),
        )
        if env_block:
            entry["env"] = env_block
        return entry

    raise ValueError(f"Unsupported installation method: {method!r}.")


def validate_config_schema(data: dict[str, Any], top_key: str) -> list[str]:
    """Validate an MCP client JSON config object; return empty list if valid."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Configuration root must be a JSON object."]
    if not isinstance(top_key, str) or not top_key.strip():
        return ["top_key must be a non-empty string."]
    if top_key not in data:
        return [f"Missing required top-level key '{top_key}'."]

    servers = data[top_key]
    if not isinstance(servers, dict):
        return [f"Top-level key '{top_key}' must map server names to objects."]

    for server_name, entry in servers.items():
        if not isinstance(server_name, str) or not server_name.strip():
            errors.append("Server entry keys must be non-empty strings.")
            continue
        if not isinstance(entry, dict):
            errors.append(f"Server '{server_name}' must be a JSON object.")
            continue

        has_command = "command" in entry
        has_url = "url" in entry
        if not has_command and not has_url:
            errors.append(f"Server '{server_name}' must define either 'command' or 'url'.")
            continue

        if has_url:
            if not _is_valid_http_url(entry["url"]):
                errors.append(
                    f"Server '{server_name}' has invalid 'url' (must be a valid public http/https URL)."
                )
            if "type" in entry and entry["type"] not in _VALID_REMOTE_TYPES:
                errors.append(
                    f"Server '{server_name}' has invalid remote 'type': {entry['type']!r}."
                )

        if has_command:
            if not _is_safe_string(entry["command"]):
                errors.append(
                    f"Server '{server_name}' must have a non-empty safe string 'command'."
                )
            if "type" in entry and entry["type"] != "stdio":
                errors.append(
                    f"Server '{server_name}' has invalid stdio 'type': {entry['type']!r}."
                )
            if "args" in entry:
                args = entry["args"]
                if not isinstance(args, list) or not all(_is_safe_string(arg) for arg in args):
                    errors.append(
                        f"Server '{server_name}' field 'args' must be a list of safe strings."
                    )
            if "env" in entry:
                env = entry["env"]
                if not isinstance(env, dict):
                    errors.append(f"Server '{server_name}' field 'env' must be an object.")
                else:
                    for env_key, env_value in env.items():
                        if not isinstance(env_key, str) or not env_key.strip():
                            errors.append(
                                f"Server '{server_name}' has invalid empty env key."
                            )
                        if not isinstance(env_value, str) or _CONTROL_CHAR_RE.search(env_value):
                            errors.append(
                                f"Server '{server_name}' env value for '{env_key}' "
                                "must be a string without control characters."
                            )

    return errors


class MCPClientConfigAdapter(ABC):
    """Abstract adapter describing an MCP client's config path and JSON schema."""

    client_id: str
    top_level_key: str

    def __init__(self, override_path: Path | None = None) -> None:
        self._override_path = Path(override_path).expanduser() if override_path else None

    @abstractmethod
    def default_config_path(self) -> Path:
        """Return the OS-appropriate default config file path for this client."""

    def config_path(self) -> Path:
        """Return the effective config file path (override if supplied, else default)."""
        if self._override_path is not None:
            return self._override_path
        return self.default_config_path()

    def build_server_entry(
        self,
        plan_data: Mapping[str, Any],
        install_result: Mapping[str, Any],
        user_config: Mapping[str, Any],
        env_var_names: list[str],
    ) -> dict[str, Any]:
        """Build a client-appropriate server entry for this adapter."""
        return build_server_entry(
            plan_data,
            install_result,
            user_config,
            env_var_names,
            client_id=self.client_id,
        )


def _windows_appdata_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata)
    return Path.home() / "AppData" / "Roaming"


def _linux_config_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg)
    return Path.home() / ".config"


class ClaudeDesktopConfigAdapter(MCPClientConfigAdapter):
    """Adapter for Claude Desktop MCP configuration."""

    client_id = "claude_desktop"
    top_level_key = "mcpServers"

    def default_config_path(self) -> Path:
        if sys.platform == "win32":
            return _windows_appdata_dir() / "Claude" / "claude_desktop_config.json"
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
        return _linux_config_dir() / "Claude" / "claude_desktop_config.json"


class CursorConfigAdapter(MCPClientConfigAdapter):
    """Adapter for Cursor MCP configuration."""

    client_id = "cursor"
    top_level_key = "mcpServers"

    def default_config_path(self) -> Path:
        return Path.home() / ".cursor" / "mcp.json"


class VSCodeConfigAdapter(MCPClientConfigAdapter):
    """Adapter for VS Code MCP configuration (official ``servers`` schema)."""

    client_id = "vscode"
    top_level_key = "servers"

    def default_config_path(self) -> Path:
        if sys.platform == "win32":
            return _windows_appdata_dir() / "Code" / "User" / "mcp.json"
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / "Code" / "User" / "mcp.json"
        return _linux_config_dir() / "Code" / "User" / "mcp.json"


_ADAPTER_REGISTRY: dict[str, type[MCPClientConfigAdapter]] = {
    "claude_desktop": ClaudeDesktopConfigAdapter,
    "cursor": CursorConfigAdapter,
    "vscode": VSCodeConfigAdapter,
}


def get_client_adapter(
    client_id: str,
    override_path: Path | None = None,
) -> MCPClientConfigAdapter:
    """Return the adapter instance for ``client_id``."""
    normalized = client_id.strip().lower() if isinstance(client_id, str) else ""
    adapter_cls = _ADAPTER_REGISTRY.get(normalized)
    if adapter_cls is None:
        supported = ", ".join(sorted(_ADAPTER_REGISTRY))
        raise ValueError(
            f"Unsupported MCP client '{client_id}'. Supported clients: {supported}."
        )
    return adapter_cls(override_path=override_path)


__all__ = [
    "ClaudeDesktopConfigAdapter",
    "CursorConfigAdapter",
    "MCPClientConfigAdapter",
    "VSCodeConfigAdapter",
    "build_server_entry",
    "derive_server_entry_key",
    "get_client_adapter",
    "validate_config_schema",
]
