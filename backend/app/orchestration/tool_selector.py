"""Tool eligibility filtering, argument schema validation, and step reference resolution."""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from jsonschema import Draft202012Validator

from app.orchestration.schemas import DiscoveredToolContext

_EXACT_STEP_REF_RE = re.compile(r"^\$step\.(\d+)(?:\.([A-Za-z0-9_.-]+))?$")
_ANY_STEP_REF_RE = re.compile(r"\$step\.(\d+)(?:\.([A-Za-z0-9_.-]+))?")

_STRIPPED = object()


def _contains_step_placeholder(value: Any) -> bool:
    if isinstance(value, str):
        return bool(_ANY_STEP_REF_RE.search(value))
    if isinstance(value, Mapping):
        return any(_contains_step_placeholder(v) for v in value.values())
    if isinstance(value, list):
        return any(_contains_step_placeholder(item) for item in value)
    return False


def _find_unresolved_paths(value: Any, prefix: str = "") -> list[str]:
    paths: list[str] = []
    if isinstance(value, str):
        if _ANY_STEP_REF_RE.search(value):
            paths.append(prefix or "<root>")
        return paths
    if isinstance(value, Mapping):
        for k, v in value.items():
            child = f"{prefix}.{k}" if prefix else str(k)
            paths.extend(_find_unresolved_paths(v, child))
        return paths
    if isinstance(value, list):
        for idx, item in enumerate(value):
            child = f"{prefix}[{idx}]"
            paths.extend(_find_unresolved_paths(item, child))
        return paths
    return paths


def _strip_placeholders(value: Any, schema: Mapping[str, Any] | None = None) -> tuple[Any, dict[str, Any]]:
    """Strip $step.<n> placeholders for pre-execution validation of literal values."""
    schema_copy = copy.deepcopy(dict(schema)) if isinstance(schema, Mapping) else {}

    if isinstance(value, str):
        if _ANY_STEP_REF_RE.search(value):
            return _STRIPPED, schema_copy
        return value, schema_copy

    if isinstance(value, Mapping):
        props = schema_copy.get("properties")
        stripped_keys: set[str] = set()
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            key_str = str(key)
            prop_schema = props.get(key_str) if isinstance(props, Mapping) else None
            cleaned_item, _ = _strip_placeholders(item, prop_schema)
            if cleaned_item is _STRIPPED:
                stripped_keys.add(key_str)
            else:
                cleaned[key_str] = cleaned_item

        if stripped_keys and isinstance(schema_copy.get("required"), list):
            schema_copy["required"] = [
                req for req in schema_copy["required"] if req not in stripped_keys
            ]
        return cleaned, schema_copy

    if isinstance(value, list):
        cleaned_list: list[Any] = []
        for item in value:
            cleaned_item, _ = _strip_placeholders(item, None)
            if cleaned_item is not _STRIPPED:
                cleaned_list.append(cleaned_item)
        return cleaned_list, schema_copy

    return value, schema_copy


def validate_tool_arguments(
    arguments: dict[str, Any],
    input_schema: dict[str, Any],
    *,
    strict: bool = False,
) -> tuple[bool, list[str]]:
    """Validate tool arguments against an MCP tool's JSON Schema.

    When strict=False (plan-time validation), `$step.<n>...` placeholders are
    stripped while all literal values and non-placeholder required fields are
    validated. When strict=True (pre-execution), any remaining placeholder fails.
    """
    if not isinstance(arguments, Mapping):
        return (False, ["Tool arguments must be a JSON object."])

    schema: dict[str, Any] = dict(input_schema) if isinstance(input_schema, Mapping) else {}
    if not schema:
        schema = {"type": "object"}

    if strict:
        unresolved = _find_unresolved_paths(arguments)
        if unresolved:
            return (
                False,
                [f"Unresolved step placeholder in argument '{path}'." for path in unresolved],
            )
        target_args = dict(arguments)
        target_schema = schema
    else:
        target_args, target_schema = _strip_placeholders(arguments, schema)
        if target_args is _STRIPPED:
            target_args = {}

    validator = Draft202012Validator(target_schema)
    errors = sorted(validator.iter_errors(target_args), key=lambda err: list(err.path))
    if not errors:
        return (True, [])

    messages: list[str] = []
    for err in errors:
        path = ".".join(str(part) for part in err.path)
        if path:
            messages.append(f"{path}: {err.message}")
        else:
            messages.append(err.message)
    return (False, messages)


def _lookup_step_path(step_output: dict[str, Any], path: str | None) -> Any:
    if not path:
        return step_output

    current: Any = step_output
    for segment in path.split("."):
        if isinstance(current, Mapping):
            if segment not in current:
                raise ValueError(f"Field '{segment}' not found in step output.")
            current = current[segment]
        elif isinstance(current, list):
            if not segment.isdigit():
                raise ValueError(f"List index '{segment}' must be numeric in step output path.")
            idx = int(segment)
            if idx < 0 or idx >= len(current):
                raise ValueError(f"List index {idx} out of range in step output path.")
            current = current[idx]
        else:
            raise TypeError(f"Cannot traverse '{segment}' on non-container step output.")
    return current


def _resolve_value(value: Any, step_outputs: Mapping[int, dict[str, Any]]) -> Any:
    if isinstance(value, str):
        exact_match = _EXACT_STEP_REF_RE.fullmatch(value.strip())
        if exact_match:
            step_num = int(exact_match.group(1))
            if step_num not in step_outputs or step_outputs[step_num] is None:
                raise ValueError(f"Referenced step {step_num} has no completed output.")
            return _lookup_step_path(step_outputs[step_num], exact_match.group(2))

        if _ANY_STEP_REF_RE.search(value):
            def _replace(match: re.Match[str]) -> str:
                step_num = int(match.group(1))
                if step_num not in step_outputs or step_outputs[step_num] is None:
                    raise ValueError(f"Referenced step {step_num} has no completed output.")
                resolved = _lookup_step_path(step_outputs[step_num], match.group(2))
                if isinstance(resolved, (dict, list)):
                    return json.dumps(resolved, ensure_ascii=False)
                return str(resolved)

            return _ANY_STEP_REF_RE.sub(_replace, value)

        return value

    if isinstance(value, Mapping):
        return {str(k): _resolve_value(v, step_outputs) for k, v in value.items()}

    if isinstance(value, list):
        return [_resolve_value(item, step_outputs) for item in value]

    return value


def resolve_step_arguments(
    raw_args: dict[str, Any],
    step_outputs: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    """Resolve `$step.<n>...` placeholders from prior completed step outputs."""
    if not isinstance(raw_args, Mapping):
        raise TypeError("raw_args must be a dictionary.")
    resolved = _resolve_value(dict(raw_args), step_outputs)
    if not isinstance(resolved, dict):
        raise TypeError("Resolved step arguments must be a dictionary.")
    return resolved


def filter_eligible_tools(
    tools: Sequence[DiscoveredToolContext],
) -> tuple[list[DiscoveredToolContext], list[str]]:
    """Separate connected+enabled tools from disconnected/disabled tools."""
    eligible: list[DiscoveredToolContext] = []
    warnings: list[str] = []

    for tool in tools:
        status = tool.connection_status.strip().lower()
        if tool.enabled and status == "connected":
            eligible.append(tool)
        else:
            warnings.append(
                f"Tool '{tool.tool_name}' on server '{tool.server_name}' is unavailable "
                f"(enabled={tool.enabled}, status='{tool.connection_status}')."
            )

    return eligible, warnings
