"""Strict JSON extraction and schema validation for LLM analysis outputs."""

from __future__ import annotations

import json
import re
from typing import Any, get_args

from pydantic import ValidationError

from app.ai.analyzer.extractors import (
    detect_missing_information,
    normalize_capabilities,
    normalize_categories,
    normalize_technologies,
    sanitize_string_list,
)
from app.ai.schemas.analysis import (
    AnalysisProjectType,
    AnalysisStatus,
    ComplexityLevel,
    RequirementAnalysis,
)

_ALLOWED_PROJECT_TYPES: frozenset[str] = frozenset(get_args(AnalysisProjectType))
_ALLOWED_COMPLEXITIES: frozenset[str] = frozenset(get_args(ComplexityLevel))
_ALLOWED_STATUSES: frozenset[str] = frozenset(get_args(AnalysisStatus))

_FENCED_BLOCK_RE = re.compile(r"```(?:json)?\s*\n?(.*?)\n?\s*```", re.DOTALL | re.IGNORECASE)
_FENCE_MARKER_RE = re.compile(r"```")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_CONTROL_OR_NEWLINE_RE = re.compile(r"[\x00-\x1f\x7f]+")
_MULTISPACE_RE = re.compile(r"\s+")

_PROJECT_TYPE_ALIASES: dict[str, AnalysisProjectType] = {
    "web_app": "web_application",
    "webapp": "web_application",
    "website": "web_application",
    "frontend": "web_application",
    "frontend_app": "web_application",
    "api": "backend_api",
    "backend": "backend_api",
    "rest_api": "backend_api",
    "graphql_api": "backend_api",
    "microservice": "backend_api",
    "fullstack": "full_stack_app",
    "full_stack": "full_stack_app",
    "fullstack_app": "full_stack_app",
    "data": "data_pipeline",
    "etl": "data_pipeline",
    "pipeline": "data_pipeline",
    "design": "design_system",
    "ui_kit": "design_system",
    "component_library": "design_system",
    "script": "automation",
    "workflow": "automation",
    "bot": "automation",
    "cli": "cli_tool",
    "command_line": "cli_tool",
    "mobile": "mobile_app",
    "ios_app": "mobile_app",
    "android_app": "mobile_app",
    "other": "general",
}

_COMPLEXITY_ALIASES: dict[str, ComplexityLevel] = {
    "simple": "low",
    "easy": "low",
    "small": "low",
    "moderate": "medium",
    "normal": "medium",
    "standard": "medium",
    "complex": "high",
    "hard": "high",
    "large": "high",
    "advanced": "high",
}

_STATUS_ALIASES: dict[str, AnalysisStatus] = {
    "complete": "completed",
    "success": "completed",
    "ok": "completed",
    "incomplete": "partial",
    "needs_info": "partial",
}

_LIST_FIELDS = (
    "technologies",
    "required_capabilities",
    "integration_categories",
    "missing_information",
    "assumptions",
)


class AnalysisValidationError(ValueError):
    """Raised when model output cannot be parsed or validated safely."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


def _to_snake_case(value: str) -> str:
    return _NON_ALNUM_RE.sub("_", value.strip().lower()).strip("_")


def extract_json_object(raw_content: str) -> dict[str, Any]:
    """Parse a JSON object from raw model text or a single markdown code fence."""
    if not isinstance(raw_content, str):
        raise AnalysisValidationError("Model response content must be a string.")

    stripped = raw_content.strip()
    if not stripped:
        raise AnalysisValidationError("Model response was empty.")

    candidate = stripped
    parsed: Any = None
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        fences = _FENCE_MARKER_RE.findall(stripped)
        if len(fences) != 2:
            raise AnalysisValidationError("Model response did not contain valid JSON.") from None
        match = _FENCED_BLOCK_RE.fullmatch(stripped)
        if match is None:
            raise AnalysisValidationError(
                "Model response contained invalid content outside JSON code block."
            ) from None
        inner = match.group(1).strip()
        try:
            parsed = json.loads(inner)
        except json.JSONDecodeError as exc:
            raise AnalysisValidationError("Model response JSON could not be parsed.") from exc

    if not isinstance(parsed, dict):
        raise AnalysisValidationError("Model response JSON must be an object.")

    return parsed


def _normalize_enum(
    payload: dict[str, Any],
    field: str,
    allowed: frozenset[str],
    aliases: dict[str, Any],
    default: str,
) -> str:
    if field not in payload or payload[field] is None:
        return default
    raw = payload[field]
    if not isinstance(raw, str):
        raise AnalysisValidationError(f"Field '{field}' must be a string.")
    snake = _to_snake_case(raw)
    if snake in allowed:
        return snake
    if snake in aliases:
        return str(aliases[snake])
    return default


def validate_and_normalize_analysis(raw_content: str, prompt_text: str) -> RequirementAnalysis:
    """Extract, normalize, ground, and strictly validate a RequirementAnalysis."""
    payload = extract_json_object(raw_content)
    if not payload:
        raise AnalysisValidationError("Model response JSON object was empty.")

    raw_summary = payload.get("project_summary")
    if not isinstance(raw_summary, str):
        raise AnalysisValidationError("Model response is missing a valid 'project_summary'.")

    summary = _CONTROL_OR_NEWLINE_RE.sub(" ", raw_summary)
    summary = _MULTISPACE_RE.sub(" ", summary).strip()
    if len(summary) > 500:
        summary = summary[:500].rstrip()
    if not summary:
        raise AnalysisValidationError("Model response 'project_summary' cannot be empty.")

    for list_field in _LIST_FIELDS:
        if (
            list_field in payload
            and payload[list_field] is not None
            and not isinstance(payload[list_field], list)
        ):
            raise AnalysisValidationError(f"Field '{list_field}' must be a list.")

    project_type = _normalize_enum(
        payload,
        "project_type",
        _ALLOWED_PROJECT_TYPES,
        _PROJECT_TYPE_ALIASES,
        "general",
    )
    complexity = _normalize_enum(
        payload,
        "complexity",
        _ALLOWED_COMPLEXITIES,
        _COMPLEXITY_ALIASES,
        "medium",
    )
    analysis_status = _normalize_enum(
        payload,
        "analysis_status",
        _ALLOWED_STATUSES,
        _STATUS_ALIASES,
        "completed",
    )

    technologies = normalize_technologies(payload.get("technologies") or [], prompt_text)
    capabilities = normalize_capabilities(payload.get("required_capabilities") or [])
    categories = normalize_categories(payload.get("integration_categories") or [], capabilities)
    raw_missing = sanitize_string_list(payload.get("missing_information") or [])
    missing_info = detect_missing_information(
        prompt_text=prompt_text,
        technologies=technologies,
        capabilities=capabilities,
        existing_missing=raw_missing,
    )
    assumptions = sanitize_string_list(payload.get("assumptions") or [])

    normalized_payload = {
        "project_summary": summary,
        "project_type": project_type,
        "technologies": technologies,
        "required_capabilities": capabilities,
        "integration_categories": categories,
        "complexity": complexity,
        "missing_information": missing_info,
        "assumptions": assumptions,
        "analysis_status": analysis_status,
    }

    try:
        return RequirementAnalysis.model_validate(normalized_payload)
    except ValidationError as exc:
        raise AnalysisValidationError(
            "Model analysis output failed schema validation."
        ) from exc
