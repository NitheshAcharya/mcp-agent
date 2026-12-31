"""Deterministic operation risk classification and canonical approval hashing."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from app.orchestration.schemas import OperationCategory, OrchestrationStepPlan

_CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")

_DESTRUCTIVE_TOKENS: frozenset[str] = frozenset(
    {
        "delete",
        "deletes",
        "deleted",
        "deleting",
        "remove",
        "removes",
        "removed",
        "removing",
        "drop",
        "drops",
        "dropped",
        "destroy",
        "destroys",
        "destroyed",
        "purge",
        "purges",
        "purged",
        "truncate",
        "truncates",
        "truncated",
        "terminate",
        "terminates",
        "terminated",
        "kill",
        "kills",
        "killed",
        "reset",
        "resets",
        "resetting",
        "exec",
        "execute",
        "executes",
        "executed",
        "shell",
        "eval",
        "evaluate",
    }
)
_DESTRUCTIVE_PHRASES: tuple[str, ...] = ("run_command", "force_push")

_DATA_MODIFICATION_TOKENS: frozenset[str] = frozenset(
    {
        "create",
        "creates",
        "created",
        "creating",
        "update",
        "updates",
        "updated",
        "updating",
        "edit",
        "edits",
        "edited",
        "editing",
        "patch",
        "patches",
        "patched",
        "write",
        "writes",
        "wrote",
        "written",
        "writing",
        "set",
        "sets",
        "setting",
        "put",
        "puts",
        "post",
        "posts",
        "posted",
        "insert",
        "inserts",
        "inserted",
        "upsert",
        "upserts",
        "upserted",
        "add",
        "adds",
        "added",
        "assign",
        "assigns",
        "assigned",
        "merge",
        "merges",
        "merged",
        "commit",
        "commits",
        "committed",
        "push",
        "pushes",
        "pushed",
        "publish",
        "publishes",
        "published",
        "send",
        "sends",
        "sent",
        "invite",
        "invites",
        "invited",
        "approve",
        "approves",
        "approved",
        "close",
        "closes",
        "closed",
        "reopen",
        "reopens",
        "reopened",
        "modify",
        "modifies",
        "modified",
        "modifying",
    }
)

_READ_ONLY_PREFIXES: tuple[str, ...] = (
    "get_",
    "list_",
    "read_",
    "search_",
    "fetch_",
    "find_",
    "describe_",
    "inspect_",
    "ping",
    "health",
    "count_",
    "check_",
)
_READ_ONLY_LEAD_TOKENS: frozenset[str] = frozenset(
    {
        "get",
        "list",
        "read",
        "search",
        "fetch",
        "find",
        "describe",
        "inspect",
        "ping",
        "health",
        "count",
        "check",
    }
)


def _tokenize(text: str) -> list[str]:
    if not text:
        return []
    decamel = _CAMEL_BOUNDARY_RE.sub(r"\1_\2", text)
    return [tok for tok in _TOKEN_SPLIT_RE.split(decamel.lower()) if tok]


def _has_destructive_marker(tokens: set[str], snake_text: str) -> bool:
    if tokens & _DESTRUCTIVE_TOKENS:
        return True
    return any(phrase in snake_text for phrase in _DESTRUCTIVE_PHRASES)


def _has_modification_marker(tokens: set[str]) -> bool:
    return bool(tokens & _DATA_MODIFICATION_TOKENS)


def classify_operation(
    tool_name: str,
    description: str = "",
    arguments: dict[str, Any] | None = None,
) -> tuple[OperationCategory, bool]:
    """Classify an MCP tool invocation into a risk category and approval requirement.

    Descriptions claiming "read-only" are never trusted when the tool name or
    other text contains destructive or mutation markers.
    """
    name_tokens = _tokenize(tool_name)
    desc_tokens = _tokenize(description)
    combined_tokens = set(name_tokens) | set(desc_tokens)
    combined_snake = "_".join([*name_tokens, *desc_tokens])

    if _has_destructive_marker(combined_tokens, combined_snake):
        return ("destructive", True)

    if arguments:
        method = str(arguments.get("method", "")).strip().upper()
        if method in {"DELETE", "DROP"}:
            return ("destructive", True)
        if method in {"POST", "PUT", "PATCH"}:
            return ("data_modification", True)
        if arguments.get("force") is True:
            return ("destructive", True)

    if _has_modification_marker(combined_tokens):
        return ("data_modification", True)

    lowered_name = tool_name.strip().lower()
    has_read_only_prefix = lowered_name.startswith(_READ_ONLY_PREFIXES) or (
        bool(name_tokens) and name_tokens[0] in _READ_ONLY_LEAD_TOKENS
    )
    if has_read_only_prefix:
        return ("read_only", False)

    return ("uncertain", True)


def compute_approval_hash(
    steps: Sequence[Mapping[str, Any] | OrchestrationStepPlan],
) -> str:
    """Compute a canonical SHA-256 hash binding approval to exact tools and arguments."""
    canonical_rows: list[list[Any]] = []
    for step in steps:
        if isinstance(step, OrchestrationStepPlan):
            step_index = step.step_index
            server_id = str(step.server_id or "")
            tool_name = step.tool_name
            arguments = step.arguments
        else:
            step_index = int(step.get("step_index", 0))
            raw_server_id = step.get("server_id")
            server_id = str(raw_server_id) if raw_server_id is not None else ""
            tool_name = str(step.get("tool_name") or "")
            raw_args = step.get("arguments")
            arguments = dict(raw_args) if isinstance(raw_args, Mapping) else {}

        canonical_args = json.dumps(
            arguments,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        canonical_rows.append([step_index, server_id, tool_name, canonical_args])

    canonical_payload = json.dumps(
        canonical_rows,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()
