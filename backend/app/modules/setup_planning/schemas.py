"""Pydantic v2 schemas for validated MCP setup planning metadata and plans."""

from __future__ import annotations

import re
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

InstallationMethod = Literal["npm", "pypi", "docker", "remote", "unknown"]
SetupPlanStatus = Literal["draft", "needs_information", "under_review", "approved", "rejected"]
SetupComplexity = Literal["low", "medium", "high"]
RiskLevel = Literal["low", "medium", "high"]
PrerequisiteType = Literal["runtime", "service", "account", "config", "network"]
ConfigFieldType = Literal["string", "boolean", "number", "path_list", "url"]
ApprovalAction = Literal["created", "edited", "regenerated", "approved", "rejected"]

_MAX_URL_LENGTH = 500
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")


def _validate_http_url(url: Any) -> str:
    """Validate that ``url`` is a safe HTTP(S) URL with a hostname, returning ``""`` if not."""
    if not isinstance(url, str):
        return ""
    candidate = url.strip()
    if not candidate or len(candidate) > _MAX_URL_LENGTH:
        return ""
    if _CONTROL_CHAR_RE.search(candidate) or any(ch.isspace() for ch in candidate):
        return ""
    try:
        parsed = urlsplit(candidate)
    except ValueError:
        return ""
    if parsed.scheme.lower() not in {"http", "https"}:
        return ""
    if not parsed.hostname:
        return ""
    return candidate


class SetupPrerequisite(BaseModel):
    """A runtime, service, account, configuration, or network requirement."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str
    type: PrerequisiteType
    required: bool = True
    description: str


class ConfigFieldSpec(BaseModel):
    """Schema description for a non-secret (or flagged-secret) configuration field."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    key: str
    label: str
    field_type: ConfigFieldType
    required: bool = False
    default_value: Any = None
    description: str = ""
    is_secret: bool = False


class EnvVarRequirement(BaseModel):
    """Required or optional environment variable NAME only — never a secret value."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str
    description: str
    required: bool = True
    is_secret: bool = True
    supply_phase: str = "Phase 7 (Secure Local Agent)"


class PermissionItem(BaseModel):
    """A permission scope or access boundary required by the MCP server."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    scope: str
    risk_level: RiskLevel
    description: str
    requires_explicit_review: bool = False


class SecurityConsideration(BaseModel):
    """Identified risk and recommended mitigation for setting up an MCP server."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    severity: RiskLevel
    title: str
    description: str
    mitigation: str


class DocumentationLink(BaseModel):
    """Validated external documentation link (HTTP/HTTPS only)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    label: str
    url: str

    @field_validator("url")
    @classmethod
    def _ensure_safe_http_url(cls, value: str) -> str:
        safe = _validate_http_url(value)
        if not safe:
            raise ValueError(
                "Documentation URL must be a valid http:// or https:// URL without "
                "control characters or whitespace (max 500 chars)."
            )
        return safe


class VerifiedSetupMetadata(BaseModel):
    """Verified, research-backed setup metadata for a single MCP server."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    server_key: str
    installation_method: InstallationMethod
    installation_target: str
    installation_method_verified: bool
    transport: str
    runtime: str
    prerequisites: list[SetupPrerequisite] = Field(default_factory=list)
    runtime_dependencies: list[str] = Field(default_factory=list)
    configuration_fields: list[ConfigFieldSpec] = Field(default_factory=list)
    required_env_vars: list[EnvVarRequirement] = Field(default_factory=list)
    required_permissions: list[PermissionItem] = Field(default_factory=list)
    security_considerations: list[SecurityConsideration] = Field(default_factory=list)
    documentation_links: list[DocumentationLink] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class SetupPlanData(BaseModel):
    """Complete Phase 6 setup plan payload (no secret values, no execution)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    server_name: str
    server_identifier: str
    package_name: str
    version: str
    registry_source: str
    verified_status: str
    installation_method: InstallationMethod
    installation_target: str
    installation_method_verified: bool
    transport: str
    runtime: str
    prerequisites: list[SetupPrerequisite] = Field(default_factory=list)
    runtime_dependencies: list[str] = Field(default_factory=list)
    configuration_fields: list[ConfigFieldSpec] = Field(default_factory=list)
    required_env_vars: list[EnvVarRequirement] = Field(default_factory=list)
    required_permissions: list[PermissionItem] = Field(default_factory=list)
    security_considerations: list[SecurityConsideration] = Field(default_factory=list)
    proposed_config: dict[str, Any] = Field(default_factory=dict)
    documentation_links: list[DocumentationLink] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    setup_complexity: SetupComplexity
    explanation: str
    notes: list[str] = Field(default_factory=list)


class ApprovalHistoryEntry(BaseModel):
    """Audit entry recording lifecycle transitions on a setup plan."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    action: ApprovalAction
    timestamp: str
    status: SetupPlanStatus
    notes: str = ""
