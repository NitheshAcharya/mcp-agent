"""Deterministic, read-only setup plan builder for Phase 6 MCP setup planning.

Transforms verified server metadata and optional user-provided non-secret
configuration into strictly validated :class:`SetupPlanData` blueprints without
executing commands, mutating external systems, or accepting secret values.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.modules.setup_planning.metadata_researcher import (
    FILESYSTEM_ALLOWED_DIRS_MISSING_MSG,
    SetupMetadataResearcher,
)
from app.modules.setup_planning.schemas import (
    ConfigFieldSpec,
    InstallationMethod,
    PermissionItem,
    SetupComplexity,
    SetupPlanData,
    SetupPlanStatus,
    VerifiedSetupMetadata,
)
from app.modules.setup_planning.security import (
    assess_permission_risks,
    sanitize_proposed_config,
    sanitize_url,
    validate_installation_target,
    validate_non_secret_config,
)

_MISSING_FIELD_MSG_RE = re.compile(
    r"^Required non-secret setting '[^']+' has not been provided yet\.$"
)
_DYNAMIC_FIELD_MISSING_MESSAGES: dict[str, str] = {
    "allowed_directories": FILESYSTEM_ALLOWED_DIRS_MISSING_MSG,
}


@dataclass(frozen=True)
class SetupPlanResult:
    """Immutable result produced by :class:`SetupPlanBuilder.build_plan`."""

    plan_data: SetupPlanData
    status: SetupPlanStatus
    setup_complexity: SetupComplexity
    installation_method: InstallationMethod


def _string_field(mapping: Mapping[str, Any], key: str, default: str = "") -> str:
    value = mapping.get(key)
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


def _has_usable_value(value: Any, field_spec: ConfigFieldSpec) -> bool:
    """Return True when ``value`` satisfies a required non-secret config field."""
    if value is None:
        return False
    if field_spec.field_type == "path_list":
        if isinstance(value, str):
            return bool(value.strip())
        return (
            isinstance(value, Sequence)
            and not isinstance(value, (bytes, bytearray))
            and any(isinstance(item, str) and bool(item.strip()) for item in value)
        )
    if field_spec.field_type in {"string", "url"}:
        return isinstance(value, str) and bool(value.strip())
    if field_spec.field_type == "boolean":
        return isinstance(value, bool)
    if field_spec.field_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return bool(value)


def _missing_required_config_messages(
    configuration_fields: Sequence[ConfigFieldSpec],
    user_config: Mapping[str, Any],
) -> list[str]:
    """Return deterministic missing-info messages for unset required non-secret fields."""
    messages: list[str] = []
    for field in configuration_fields:
        if not field.required or field.is_secret:
            continue
        if field.key in user_config and _has_usable_value(user_config[field.key], field):
            continue
        if _has_usable_value(field.default_value, field):
            continue
        messages.append(
            f"Required non-secret setting '{field.key}' has not been provided yet."
        )
    return messages


def _dedupe_strings(items: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        cleaned = item.strip()
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def _merge_missing_information(
    base_missing: Sequence[str],
    configuration_fields: Sequence[ConfigFieldSpec],
    user_config: Mapping[str, Any],
) -> list[str]:
    """Recompute auto-generated required-field gaps while preserving other items."""
    dynamic_messages = {msg.casefold() for msg in _DYNAMIC_FIELD_MISSING_MESSAGES.values()}
    preserved = [
        item
        for item in base_missing
        if not _MISSING_FIELD_MSG_RE.match(item.strip())
        and item.strip().casefold() not in dynamic_messages
    ]
    field_gaps = _missing_required_config_messages(configuration_fields, user_config)
    for field in configuration_fields:
        dynamic_msg = _DYNAMIC_FIELD_MISSING_MESSAGES.get(field.key)
        if not dynamic_msg or not field.required or field.is_secret:
            continue
        has_user_val = field.key in user_config and _has_usable_value(user_config[field.key], field)
        has_default_val = _has_usable_value(field.default_value, field)
        if not has_user_val and not has_default_val:
            field_gaps.append(dynamic_msg)
    return _dedupe_strings([*preserved, *field_gaps])


def _compute_setup_complexity(
    *,
    installation_method: InstallationMethod,
    installation_method_verified: bool,
    required_env_var_count: int,
    permissions: Sequence[PermissionItem],
    missing_information: Sequence[str],
) -> SetupComplexity:
    """Deterministically classify setup complexity into ``low``, ``medium``, or ``high``."""
    has_high_risk_permission = any(perm.risk_level == "high" for perm in permissions)
    if (
        installation_method == "unknown"
        or required_env_var_count >= 3
        or has_high_risk_permission
        or len(missing_information) >= 3
    ):
        return "high"
    if (
        installation_method_verified
        and required_env_var_count <= 1
        and not has_high_risk_permission
        and len(missing_information) == 0
    ):
        return "low"
    return "medium"


def _build_proposed_config(
    *,
    server_id: str,
    meta: VerifiedSetupMetadata,
    validated_user_config: dict[str, Any],
) -> dict[str, Any]:
    """Build a read-only, non-executable JSON configuration blueprint."""
    env_placeholders = {env.name: f"<{env.name.upper()}>" for env in meta.required_env_vars}

    if meta.installation_method in {"npm", "pypi", "docker"}:
        blueprint: dict[str, Any] = {
            "server_id": server_id,
            "installation_method": meta.installation_method,
            "package_or_image": meta.installation_target,
            "transport": meta.transport,
            "non_secret_config": validated_user_config,
            "env_placeholders": env_placeholders,
        }
    elif meta.installation_method == "remote":
        blueprint = {
            "server_id": server_id,
            "installation_method": "remote",
            "endpoint_url": meta.installation_target,
            "transport": meta.transport,
            "env_placeholders": env_placeholders,
        }
        if validated_user_config:
            blueprint["non_secret_config"] = validated_user_config
    else:
        blueprint = {
            "server_id": server_id,
            "installation_method": "unknown",
            "status": "requires_verified_metadata",
        }
        if validated_user_config:
            blueprint["non_secret_config"] = validated_user_config

    return sanitize_proposed_config(blueprint)


def _validate_verified_target(meta: VerifiedSetupMetadata) -> None:
    """Apply defense-in-depth validation to a verified installation target."""
    if not meta.installation_method_verified or not meta.installation_target:
        return
    if meta.installation_method == "remote":
        sanitize_url(meta.installation_target)
    elif meta.installation_method in {"npm", "pypi", "docker"}:
        validate_installation_target(
            meta.installation_target,
            field_name="installation_target",
        )


def _assess_permissions(permissions: Sequence[PermissionItem]) -> list[PermissionItem]:
    """Flag dangerous scopes via :func:`assess_permission_risks` and re-validate."""
    raw_items = [perm.model_dump() for perm in permissions]
    assessed = assess_permission_risks(raw_items)
    return [PermissionItem.model_validate(item) for item in assessed]


def _build_explanation(
    *,
    server_name: str,
    installation_method: InstallationMethod,
    installation_target: str,
    installation_method_verified: bool,
    transport: str,
    required_env_vars: Sequence[Any],
    permissions: Sequence[PermissionItem],
    missing_information: Sequence[str],
    analysis: Mapping[str, Any] | None = None,
) -> str:
    """Generate a concise, factual explanation without secret values or shell commands."""
    parts: list[str] = []

    if installation_method_verified and installation_target:
        parts.append(
            f"This Phase 6 setup plan prepares '{server_name}' for Phase 7 (Secure Local Agent) "
            f"using verified '{installation_method}' metadata ({installation_target}) over "
            f"'{transport}' transport. No installation or execution occurs in Phase 6."
        )
    else:
        parts.append(
            f"This Phase 6 setup plan for '{server_name}' could not verify a safe installation "
            f"method or target ({installation_method}) over '{transport}' transport. No "
            "installation or execution occurs in Phase 6."
        )

    if isinstance(analysis, Mapping):
        project_type = _string_field(analysis, "project_type")
        if project_type:
            parts.append(f"Targeted for project context: {project_type}.")

    if required_env_vars:
        env_names = ", ".join(env.name for env in required_env_vars)
        parts.append(
            f"Referenced environment variable names (placeholders only, supplied in Phase 7): "
            f"{env_names}."
        )
    else:
        parts.append("No required environment variable placeholders are listed.")

    high_risk_scopes = [perm.scope for perm in permissions if perm.risk_level == "high"]
    if high_risk_scopes:
        scopes_text = ", ".join(high_risk_scopes)
        parts.append(
            f"Security review warning: {len(high_risk_scopes)} high-risk permission scope(s) "
            f"require explicit human review ({scopes_text})."
        )

    if missing_information:
        parts.append(
            f"Missing information ({len(missing_information)} item(s)) must be resolved before "
            "approval: " + " ".join(missing_information)
        )

    return " ".join(parts)


class SetupPlanBuilder:
    """Constructs and updates validated Phase 6 MCP setup plans."""

    def __init__(self, metadata_researcher: SetupMetadataResearcher | None = None) -> None:
        self._researcher = metadata_researcher or SetupMetadataResearcher()

    def build_plan(
        self,
        server_meta: Mapping[str, Any],
        analysis: Mapping[str, Any] | None = None,
        user_config: Mapping[str, Any] | None = None,
    ) -> SetupPlanResult:
        """Build a strictly validated, read-only setup plan from server metadata."""
        meta = self._researcher.research(server_meta)
        _validate_verified_target(meta)

        secret_env_names = [env.name for env in meta.required_env_vars if env.is_secret]
        validated_user_config = (
            validate_non_secret_config(user_config, known_secret_env_vars=secret_env_names)
            if user_config is not None
            else {}
        )

        permissions = _assess_permissions(meta.required_permissions)
        missing_information = _merge_missing_information(
            meta.missing_information,
            meta.configuration_fields,
            validated_user_config,
        )

        required_env_count = sum(1 for env in meta.required_env_vars if env.required)
        setup_complexity = _compute_setup_complexity(
            installation_method=meta.installation_method,
            installation_method_verified=meta.installation_method_verified,
            required_env_var_count=required_env_count,
            permissions=permissions,
            missing_information=missing_information,
        )

        status: SetupPlanStatus = (
            "needs_information"
            if (not meta.installation_method_verified or len(missing_information) > 0)
            else "draft"
        )

        server_name = _string_field(server_meta, "name", default=meta.server_key)
        server_identifier = (
            _string_field(server_meta, "registry_identifier")
            or _string_field(server_meta, "id")
            or _string_field(server_meta, "server_id")
            or meta.server_key
        )
        server_id = (
            _string_field(server_meta, "id")
            or _string_field(server_meta, "server_id")
            or server_identifier
        )
        package_name = (
            _string_field(server_meta, "package_name")
            or meta.installation_target
            or meta.server_key
        )
        version = _string_field(server_meta, "version", default="")
        registry_source = _string_field(server_meta, "registry_source", default="unknown")
        verified_status = _string_field(server_meta, "verified_status", default="unverified")

        proposed_config = _build_proposed_config(
            server_id=server_id,
            meta=meta,
            validated_user_config=validated_user_config,
        )

        explanation = _build_explanation(
            server_name=server_name,
            installation_method=meta.installation_method,
            installation_target=meta.installation_target,
            installation_method_verified=meta.installation_method_verified,
            transport=meta.transport,
            required_env_vars=meta.required_env_vars,
            permissions=permissions,
            missing_information=missing_information,
            analysis=analysis,
        )

        plan_data = SetupPlanData.model_validate(
            {
                "server_name": server_name,
                "server_identifier": server_identifier,
                "package_name": package_name,
                "version": version,
                "registry_source": registry_source,
                "verified_status": verified_status,
                "installation_method": meta.installation_method,
                "installation_target": meta.installation_target,
                "installation_method_verified": meta.installation_method_verified,
                "transport": meta.transport,
                "runtime": meta.runtime,
                "prerequisites": [item.model_dump() for item in meta.prerequisites],
                "runtime_dependencies": list(meta.runtime_dependencies),
                "configuration_fields": [item.model_dump() for item in meta.configuration_fields],
                "required_env_vars": [item.model_dump() for item in meta.required_env_vars],
                "required_permissions": [item.model_dump() for item in permissions],
                "security_considerations": [
                    item.model_dump() for item in meta.security_considerations
                ],
                "proposed_config": proposed_config,
                "documentation_links": [item.model_dump() for item in meta.documentation_links],
                "missing_information": missing_information,
                "setup_complexity": setup_complexity,
                "explanation": explanation,
                "notes": list(meta.notes),
            }
        )

        return SetupPlanResult(
            plan_data=plan_data,
            status=status,
            setup_complexity=setup_complexity,
            installation_method=meta.installation_method,
        )

    def apply_user_config_edit(
        self,
        existing_plan_data: Mapping[str, Any],
        user_config: Mapping[str, Any],
    ) -> tuple[SetupPlanData, SetupPlanStatus]:
        """Validate and apply non-secret user configuration edits to an existing plan."""
        existing = SetupPlanData.model_validate(existing_plan_data)
        secret_env_names = [env.name for env in existing.required_env_vars if env.is_secret]
        validated_user_config = validate_non_secret_config(
            user_config,
            known_secret_env_vars=secret_env_names,
        )

        updated_proposed = dict(existing.proposed_config)
        updated_proposed["non_secret_config"] = validated_user_config
        sanitized_proposed = sanitize_proposed_config(updated_proposed)

        updated_missing = _merge_missing_information(
            existing.missing_information,
            existing.configuration_fields,
            validated_user_config,
        )
        required_env_count = sum(1 for env in existing.required_env_vars if env.required)
        updated_complexity = _compute_setup_complexity(
            installation_method=existing.installation_method,
            installation_method_verified=existing.installation_method_verified,
            required_env_var_count=required_env_count,
            permissions=existing.required_permissions,
            missing_information=updated_missing,
        )
        updated_explanation = _build_explanation(
            server_name=existing.server_name,
            installation_method=existing.installation_method,
            installation_target=existing.installation_target,
            installation_method_verified=existing.installation_method_verified,
            transport=existing.transport,
            required_env_vars=existing.required_env_vars,
            permissions=existing.required_permissions,
            missing_information=updated_missing,
        )

        payload = existing.model_dump()
        payload["proposed_config"] = sanitized_proposed
        payload["missing_information"] = updated_missing
        payload["setup_complexity"] = updated_complexity
        payload["explanation"] = updated_explanation

        updated_plan = SetupPlanData.model_validate(payload)
        new_status: SetupPlanStatus = (
            "needs_information"
            if (not updated_plan.installation_method_verified or len(updated_missing) > 0)
            else "under_review"
        )
        return updated_plan, new_status


__all__ = ["SetupPlanBuilder", "SetupPlanResult"]
