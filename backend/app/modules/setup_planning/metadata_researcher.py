"""Read-only metadata researcher for MCP server setup planning.

Combines verified Official MCP Registry v0.1 ``install_metadata`` with a curated
table of documentation-verified profiles for well-known MCP servers. Performs
zero network mutations, zero shell executions, and never invents fake package
commands, environment variable names, or documentation URLs.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from app.modules.setup_planning.schemas import (
    ConfigFieldSpec,
    DocumentationLink,
    EnvVarRequirement,
    InstallationMethod,
    PermissionItem,
    SecurityConsideration,
    SetupPrerequisite,
    VerifiedSetupMetadata,
    _validate_http_url,
)

_MAX_IDENTIFIER_LENGTH = 256
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_SHELL_META_TOKENS = (";", "&&", "||", "|", "`", "$(", "\n", "\r", "<", ">")
_SAFE_PACKAGE_ID_RE = re.compile(r"^[A-Za-z0-9@._/:+-]+$")
_REVERSE_DNS_ID_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+/[A-Za-z0-9._-]+$")
FILESYSTEM_ALLOWED_DIRS_MISSING_MSG = (
    "Specify the exact allowed directory paths before local execution."
)

_RUNTIME_TO_INSTALL_METHOD: dict[str, InstallationMethod] = {
    "node": "npm",
    "npm": "npm",
    "python": "pypi",
    "pypi": "pypi",
    "docker": "docker",
    "oci": "docker",
}

_REGISTRY_TYPE_TO_METHOD: dict[str, InstallationMethod] = {
    "npm": "npm",
    "pypi": "pypi",
    "oci": "docker",
    "docker": "docker",
}

_METHOD_TO_RUNTIME: dict[InstallationMethod, str] = {
    "npm": "node",
    "pypi": "python",
    "docker": "docker",
    "remote": "remote",
    "unknown": "unknown",
}


def validate_doc_url(url: Any) -> str:
    """Return ``url`` if it is a safe HTTP(S) URL (max 500 chars), else ``""``.

    Rejects ``javascript:``, ``data:``, ``file:``, empty values, control
    characters, whitespace, and malformed hostnames.
    """
    return _validate_http_url(url)


def _is_safe_package_identifier(identifier: Any) -> bool:
    if not isinstance(identifier, str):
        return False
    candidate = identifier.strip()
    if not candidate or len(candidate) > _MAX_IDENTIFIER_LENGTH:
        return False
    if _CONTROL_CHAR_RE.search(candidate) or any(ch.isspace() for ch in candidate):
        return False
    if any(token in candidate for token in _SHELL_META_TOKENS):
        return False
    if candidate.startswith("-") or ".." in candidate or "://" in candidate:
        return False
    return bool(_SAFE_PACKAGE_ID_RE.fullmatch(candidate))


def _clean_text(value: Any, max_length: int = 256) -> str:
    if not isinstance(value, str):
        return ""
    cleaned = _CONTROL_CHAR_RE.sub(" ", value).strip()
    return cleaned[:max_length]


def extract_verified_install_method(
    server_meta: Mapping[str, Any],
) -> tuple[InstallationMethod, str, bool]:
    """Extract a verified installation method and target from ``server_meta``.

    Inspects ``install_metadata.packages`` and ``install_metadata.remotes``
    (Official MCP Registry v0.1 format) first, then falls back conservatively to
    ``package_name`` / ``runtime`` / ``transport``. Never accepts malformed or
    shell-like identifiers.

    Returns ``(installation_method, installation_target, is_verified)``.
    """
    install_meta = server_meta.get("install_metadata")
    if isinstance(install_meta, Mapping):
        packages = install_meta.get("packages")
        if isinstance(packages, list):
            for pkg in packages:
                if not isinstance(pkg, Mapping):
                    continue
                reg_type = _clean_text(
                    pkg.get("registry_type") or pkg.get("registryType")
                ).lower()
                raw_id = pkg.get("identifier")
                method = _REGISTRY_TYPE_TO_METHOD.get(reg_type)
                if method and _is_safe_package_identifier(raw_id):
                    return (method, str(raw_id).strip(), True)

        remotes = install_meta.get("remotes")
        if isinstance(remotes, list):
            for remote in remotes:
                if not isinstance(remote, Mapping):
                    continue
                safe_url = validate_doc_url(remote.get("url"))
                if safe_url:
                    return ("remote", safe_url, True)

        has_packages = install_meta.get("has_packages")
        has_remotes = install_meta.get("has_remotes")
        if has_packages is False and has_remotes is False:
            return ("unknown", "", False)

    runtime = _clean_text(server_meta.get("runtime")).lower()
    transport = _clean_text(server_meta.get("transport")).lower()
    package_name = server_meta.get("package_name")
    registry_identifier = _clean_text(server_meta.get("registry_identifier"))

    if runtime == "remote" or transport in {"streamable-http", "http-sse", "sse"}:
        for url_key in ("remote_url", "package_name"):
            safe_url = validate_doc_url(server_meta.get(url_key))
            if safe_url:
                return ("remote", safe_url, True)
        if runtime == "remote":
            return ("unknown", "", False)

    if isinstance(package_name, str) and _is_safe_package_identifier(package_name):
        cleaned_pkg = package_name.strip()
        is_registry_placeholder = bool(
            registry_identifier
            and cleaned_pkg.lower() == registry_identifier.lower()
            and _REVERSE_DNS_ID_RE.fullmatch(cleaned_pkg)
        )
        method = _RUNTIME_TO_INSTALL_METHOD.get(runtime)
        if method and not is_registry_placeholder:
            return (method, cleaned_pkg, True)

    return ("unknown", "", False)


# Curated profiles containing ONLY facts verified against official documentation
# and package registries during Phase 6 research. Never store secret values here.
VERIFIED_SERVER_PROFILES: dict[str, VerifiedSetupMetadata] = {
    "github-mcp-server": VerifiedSetupMetadata(
        server_key="github-mcp-server",
        installation_method="docker",
        installation_target="ghcr.io/github/github-mcp-server",
        installation_method_verified=True,
        transport="stdio",
        runtime="docker",
        prerequisites=[
            SetupPrerequisite(
                name="Docker Engine",
                type="runtime",
                required=True,
                description="Required to run the official ghcr.io/github/github-mcp-server image locally.",
            ),
            SetupPrerequisite(
                name="GitHub account",
                type="account",
                required=True,
                description=(
                    "GitHub account for OAuth or a fine-grained Personal Access Token (PAT) "
                    "scoped to the repositories you want to expose."
                ),
            ),
            SetupPrerequisite(
                name="Alternative hosted remote endpoint",
                type="network",
                required=False,
                description=(
                    "GitHub also hosts a remote MCP server at https://api.githubcopilot.com/mcp "
                    "(with a /readonly variant) using OAuth authentication."
                ),
            ),
        ],
        runtime_dependencies=["docker"],
        configuration_fields=[
            ConfigFieldSpec(
                key="toolsets",
                label="Enabled Toolsets (GITHUB_TOOLSETS)",
                field_type="string",
                required=False,
                default_value="context,issues,pull_requests,repos,users",
                description=(
                    "Comma-separated toolsets to enable (or 'all'). Default set loads "
                    "context, issues, pull_requests, repos, and users."
                ),
            ),
            ConfigFieldSpec(
                key="read_only",
                label="Read-Only Mode (GITHUB_READ_ONLY)",
                field_type="boolean",
                required=False,
                default_value=True,
                description=(
                    "When enabled, disables write-capable GitHub tools and takes precedence "
                    "over toolset configuration."
                ),
            ),
        ],
        required_env_vars=[
            EnvVarRequirement(
                name="GITHUB_PERSONAL_ACCESS_TOKEN",
                description=(
                    "GitHub Personal Access Token used by the official Docker server "
                    "(overrides OAuth if both are present). Secret values are stored only during local execution."
                ),
                required=True,
                is_secret=True,
            ),
            EnvVarRequirement(
                name="GITHUB_TOOLSETS",
                description="Optional comma-separated list of GitHub MCP toolsets to load.",
                required=False,
                is_secret=False,
            ),
            EnvVarRequirement(
                name="GITHUB_READ_ONLY",
                description="Optional flag to restrict the server to read-only tools.",
                required=False,
                is_secret=False,
            ),
        ],
        required_permissions=[
            PermissionItem(
                scope="repositories:read_write",
                risk_level="high",
                description=(
                    "Read and (unless GITHUB_READ_ONLY is enabled) modify repositories, "
                    "pull requests, and issues covered by the token."
                ),
                requires_explicit_review=True,
            ),
            PermissionItem(
                scope="account:metadata_read",
                risk_level="low",
                description="Read authenticated user/context metadata via default toolsets.",
                requires_explicit_review=False,
            ),
        ],
        security_considerations=[
            SecurityConsideration(
                severity="high",
                title="Over-scoped Personal Access Token",
                description=(
                    "A classic or broadly scoped PAT grants the agent access beyond the "
                    "repositories required for the task."
                ),
                mitigation=(
                    "Issue a fine-grained PAT limited to specific repositories and enable "
                    "GITHUB_READ_ONLY (or the /readonly remote endpoint) when writes are unnecessary."
                ),
            ),
            SecurityConsideration(
                severity="medium",
                title="Untrusted issue/PR prompt injection",
                description=(
                    "Reading external issue or pull request text can expose the agent to "
                    "prompt injection attempting write actions."
                ),
                mitigation=(
                    "Restrict enabled toolsets via GITHUB_TOOLSETS and require explicit "
                    "human approval before write operations."
                ),
            ),
        ],
        documentation_links=[
            DocumentationLink(
                label="Official GitHub MCP Server Repository",
                url="https://github.com/github/github-mcp-server",
            ),
            DocumentationLink(
                label="GitHub Remote MCP Endpoint",
                url="https://api.githubcopilot.com/mcp",
            ),
        ],
        missing_information=[],
        notes=[
            "Official replacement for the deprecated @modelcontextprotocol/server-github npm package.",
            "Supports both Docker stdio (ghcr.io/github/github-mcp-server) and hosted remote HTTP/OAuth.",
        ],
    ),
    "@modelcontextprotocol/server-github": VerifiedSetupMetadata(
        server_key="@modelcontextprotocol/server-github",
        installation_method="npm",
        installation_target="@modelcontextprotocol/server-github",
        installation_method_verified=True,
        transport="stdio",
        runtime="node",
        prerequisites=[
            SetupPrerequisite(
                name="Migration to official GitHub MCP server",
                type="config",
                required=True,
                description=(
                    "@modelcontextprotocol/server-github was deprecated and retired in April 2025. "
                    "Prefer github/github-mcp-server (Docker or remote) for new setups."
                ),
            ),
            SetupPrerequisite(
                name="Node.js / npm",
                type="runtime",
                required=True,
                description="Required only if auditing a legacy npm-based setup.",
            ),
        ],
        runtime_dependencies=["node", "npx"],
        configuration_fields=[],
        required_env_vars=[
            EnvVarRequirement(
                name="GITHUB_PERSONAL_ACCESS_TOKEN",
                description="Legacy GitHub PAT environment variable name.",
                required=True,
                is_secret=True,
            ),
        ],
        required_permissions=[
            PermissionItem(
                scope="repositories:token_scoped",
                risk_level="high",
                description="Accesses GitHub repositories and APIs according to the supplied PAT.",
                requires_explicit_review=True,
            ),
        ],
        security_considerations=[
            SecurityConsideration(
                severity="high",
                title="Deprecated and retired npm package",
                description=(
                    "@modelcontextprotocol/server-github was officially deprecated in April 2025 "
                    "and no longer receives updates or security fixes."
                ),
                mitigation=(
                    "Migrate to github/github-mcp-server (ghcr.io/github/github-mcp-server or "
                    "https://api.githubcopilot.com/mcp)."
                ),
            ),
        ],
        documentation_links=[
            DocumentationLink(
                label="Official Replacement: github/github-mcp-server",
                url="https://github.com/github/github-mcp-server",
            ),
        ],
        missing_information=[
            "Confirm whether this plan should migrate to github/github-mcp-server instead of the deprecated package.",
        ],
        notes=[
            "DEPRECATED: @modelcontextprotocol/server-github was retired in April 2025.",
        ],
    ),
    "@modelcontextprotocol/server-filesystem": VerifiedSetupMetadata(
        server_key="@modelcontextprotocol/server-filesystem",
        installation_method="npm",
        installation_target="@modelcontextprotocol/server-filesystem",
        installation_method_verified=True,
        transport="stdio",
        runtime="node",
        prerequisites=[
            SetupPrerequisite(
                name="Node.js / npm (npx)",
                type="runtime",
                required=True,
                description=(
                    "Required to execute @modelcontextprotocol/server-filesystem. "
                    "On Windows, MCP clients often need 'cmd /c' to invoke npx."
                ),
            ),
            SetupPrerequisite(
                name="Explicit allowed directory paths",
                type="config",
                required=True,
                description=(
                    "The server refuses to start without explicit UTF-8 directory path arguments "
                    "defining its sandbox allowlist."
                ),
            ),
        ],
        runtime_dependencies=["node", "npx"],
        configuration_fields=[
            ConfigFieldSpec(
                key="allowed_directories",
                label="Allowed Directories",
                field_type="path_list",
                required=True,
                default_value=[],
                description="Explicit absolute directory paths the server is permitted to access.",
            ),
            ConfigFieldSpec(
                key="read_only",
                label="Read-Only Flag (--read-only)",
                field_type="boolean",
                required=False,
                default_value=True,
                description=(
                    "Restricts the server to tools annotated readOnlyHint: true, disabling "
                    "write, move, and delete tools."
                ),
            ),
            ConfigFieldSpec(
                key="read_only_dirs",
                label="Read-Only Sub-Directories (--read-only-dir)",
                field_type="path_list",
                required=False,
                default_value=[],
                description="Specific directories to mark read-only when other paths allow writes.",
            ),
        ],
        required_env_vars=[],
        required_permissions=[
            PermissionItem(
                scope="filesystem:read_allowed_dirs",
                risk_level="medium",
                description="Read files inside the explicitly configured allowed directories.",
                requires_explicit_review=True,
            ),
            PermissionItem(
                scope="filesystem:write_delete_allowed_dirs",
                risk_level="high",
                description=(
                    "Create, edit, move, or delete files inside allowed directories when "
                    "--read-only is not set."
                ),
                requires_explicit_review=True,
            ),
        ],
        security_considerations=[
            SecurityConsideration(
                severity="high",
                title="Path traversal and symlink escape risk",
                description=(
                    "Broad allowlists (such as home directories or repo roots containing .env files) "
                    "can expose sensitive local files or allow symlink-based escapes."
                ),
                mitigation=(
                    "Allowlist only the minimal working directories needed, avoid directories "
                    "with secrets/credentials, and ensure paths are valid UTF-8 absolute paths."
                ),
            ),
            SecurityConsideration(
                severity="high",
                title="Unintended file modification or deletion",
                description=(
                    "Write and delete tools can destructively alter project files if left enabled."
                ),
                mitigation=(
                    "Start with --read-only or --read-only-dir flags and avoid "
                    "--allow-unconfirmed-delete."
                ),
            ),
        ],
        documentation_links=[
            DocumentationLink(
                label="Official npm package (@modelcontextprotocol/server-filesystem)",
                url="https://www.npmjs.com/package/@modelcontextprotocol/server-filesystem",
            ),
            DocumentationLink(
                label="Model Context Protocol Servers Repository",
                url="https://github.com/modelcontextprotocol/servers",
            ),
        ],
        missing_information=[
            FILESYSTEM_ALLOWED_DIRS_MISSING_MSG,
        ],
        notes=[
            "Supports stdio (default) and Streamable HTTP (--transport streamable-http).",
            "No API key or environment variable is required.",
        ],
    ),
    "@modelcontextprotocol/server-postgres": VerifiedSetupMetadata(
        server_key="@modelcontextprotocol/server-postgres",
        installation_method="npm",
        installation_target="@modelcontextprotocol/server-postgres",
        installation_method_verified=True,
        transport="stdio",
        runtime="node",
        prerequisites=[
            SetupPrerequisite(
                name="Node.js / npm (npx)",
                type="runtime",
                required=True,
                description="Required to run the archived Node.js package if auditing a legacy setup.",
            ),
            SetupPrerequisite(
                name="PostgreSQL database instance",
                type="service",
                required=True,
                description=(
                    "Target PostgreSQL database accessible via connection URI (passed as CLI "
                    "argument) or standard libpq connection environment variables."
                ),
            ),
        ],
        runtime_dependencies=["node", "npx"],
        configuration_fields=[
            ConfigFieldSpec(
                key="database_url",
                label="PostgreSQL Connection URI",
                field_type="string",
                required=True,
                default_value="",
                description=(
                    "PostgreSQL connection string argument. May contain credentials; supply "
                    "only during local execution, never in setup plan drafts."
                ),
                is_secret=True,
            ),
        ],
        required_env_vars=[
            EnvVarRequirement(
                name="PGPASSWORD",
                description=(
                    "Optional standard libpq password variable when not embedding credentials "
                    "in a connection URI."
                ),
                required=False,
                is_secret=True,
            ),
            EnvVarRequirement(
                name="PGHOST",
                description="Optional standard libpq host variable.",
                required=False,
                is_secret=False,
            ),
            EnvVarRequirement(
                name="PGPORT",
                description="Optional standard libpq port variable.",
                required=False,
                is_secret=False,
            ),
            EnvVarRequirement(
                name="PGDATABASE",
                description="Optional standard libpq database name variable.",
                required=False,
                is_secret=False,
            ),
            EnvVarRequirement(
                name="PGUSER",
                description="Optional standard libpq username variable.",
                required=False,
                is_secret=False,
            ),
        ],
        required_permissions=[
            PermissionItem(
                scope="database:sql_query",
                risk_level="high",
                description="Execute SQL queries and inspect schemas on the target PostgreSQL DB.",
                requires_explicit_review=True,
            ),
        ],
        security_considerations=[
            SecurityConsideration(
                severity="high",
                title="Archived and unmaintained package",
                description=(
                    "@modelcontextprotocol/server-postgres was moved to "
                    "modelcontextprotocol/servers-archived on May 29, 2025 with no bug fixes, "
                    "security patches, or security guarantees."
                ),
                mitigation=(
                    "Evaluate actively maintained PostgreSQL MCP servers in the official MCP "
                    "Registry before deploying to any non-disposable environment."
                ),
            ),
            SecurityConsideration(
                severity="high",
                title="Database credential exposure and privilege escalation",
                description=(
                    "Connecting with an admin/write role or exposing connection URIs risks "
                    "data modification, exfiltration, or credential leakage."
                ),
                mitigation=(
                    "Use a dedicated read-only PostgreSQL role with minimal table/schema grants, "
                    "and defer credential injection to local execution."
                ),
            ),
        ],
        documentation_links=[
            DocumentationLink(
                label="Archived MCP Servers Repository",
                url="https://github.com/modelcontextprotocol/servers-archived",
            ),
        ],
        missing_information=[
            "Confirm whether to migrate to an actively maintained PostgreSQL MCP server.",
            "Identify the target database role and confirm it is read-only.",
        ],
        notes=[
            "ARCHIVED (May 29, 2025): no longer maintained and carries no official security guarantees.",
        ],
    ),
    "mcp-server-sqlite": VerifiedSetupMetadata(
        server_key="mcp-server-sqlite",
        installation_method="pypi",
        installation_target="mcp-server-sqlite",
        installation_method_verified=True,
        transport="stdio",
        runtime="python",
        prerequisites=[
            SetupPrerequisite(
                name="Python / uvx",
                type="runtime",
                required=True,
                description="Typically invoked via uvx or Python module execution.",
            ),
            SetupPrerequisite(
                name="Local SQLite database file",
                type="config",
                required=True,
                description="Path to the target SQLite database file passed as a CLI argument.",
            ),
        ],
        runtime_dependencies=["python", "uvx"],
        configuration_fields=[
            ConfigFieldSpec(
                key="db_path",
                label="SQLite Database Path",
                field_type="string",
                required=True,
                default_value="",
                description="Absolute path to the target local SQLite database file.",
            ),
        ],
        required_env_vars=[
            EnvVarRequirement(
                name="PYTHONIOENCODING",
                description=(
                    "Optional Python encoding setting (e.g., utf-8) often needed on Windows "
                    "for stdio transport."
                ),
                required=False,
                is_secret=False,
            ),
        ],
        required_permissions=[
            PermissionItem(
                scope="sqlite:local_db_access",
                risk_level="medium",
                description="Read (and potentially query/modify) data in the target SQLite file.",
                requires_explicit_review=True,
            ),
        ],
        security_considerations=[
            SecurityConsideration(
                severity="high",
                title="Archived and unmaintained package",
                description=(
                    "mcp-server-sqlite was moved to modelcontextprotocol/servers-archived on "
                    "May 29, 2025 and receives no security patches or maintenance."
                ),
                mitigation=(
                    "Evaluate actively maintained SQLite MCP alternatives in the official MCP "
                    "Registry before production use."
                ),
            ),
            SecurityConsideration(
                severity="medium",
                title="Direct local database file access",
                description=(
                    "Pointing the server at a live database risks unintended writes or exposure "
                    "of sensitive rows."
                ),
                mitigation=(
                    "Use a read-only OS file permission or a sanitized copy of the SQLite file."
                ),
            ),
        ],
        documentation_links=[
            DocumentationLink(
                label="Archived MCP Servers Repository",
                url="https://github.com/modelcontextprotocol/servers-archived",
            ),
        ],
        missing_information=[
            "Specify the local SQLite database file path before local execution.",
            "Confirm whether to switch to an actively maintained SQLite MCP server.",
        ],
        notes=[
            "ARCHIVED (May 29, 2025): no longer maintained and carries no official security guarantees.",
        ],
    ),
    "figma": VerifiedSetupMetadata(
        server_key="figma",
        installation_method="remote",
        installation_target="https://mcp.figma.com/mcp",
        installation_method_verified=True,
        transport="streamable-http",
        runtime="remote",
        prerequisites=[
            SetupPrerequisite(
                name="Figma account",
                type="account",
                required=True,
                description="Requires browser-based OAuth sign-in to authorize Figma access.",
            ),
            SetupPrerequisite(
                name="Approved MCP client",
                type="config",
                required=True,
                description=(
                    "Figma's remote endpoint enforces dynamic client registration restricted to "
                    "approved catalog clients (e.g., Claude Code, Cursor, VS Code, Xcode)."
                ),
            ),
            SetupPrerequisite(
                name="HTTPS access to mcp.figma.com",
                type="network",
                required=True,
                description="Outbound HTTPS connectivity to https://mcp.figma.com/mcp.",
            ),
        ],
        runtime_dependencies=[],
        configuration_fields=[
            ConfigFieldSpec(
                key="endpoint_url",
                label="Figma Remote MCP URL",
                field_type="url",
                required=True,
                default_value="https://mcp.figma.com/mcp",
                description="Official hosted Figma remote MCP server endpoint.",
            ),
        ],
        required_env_vars=[],
        required_permissions=[
            PermissionItem(
                scope="figma:file_context_read",
                risk_level="medium",
                description="Read Figma design files, frames, and components linked by the user.",
                requires_explicit_review=True,
            ),
            PermissionItem(
                scope="figma:canvas_write",
                risk_level="medium",
                description="Create or modify native Figma frames and components (write-to-canvas).",
                requires_explicit_review=True,
            ),
        ],
        security_considerations=[
            SecurityConsideration(
                severity="medium",
                title="OAuth client allowlist restriction",
                description=(
                    "Unapproved custom MCP proxies/gateways cannot complete dynamic client "
                    "registration against mcp.figma.com (e.g., Invalid scope: mcp:connect)."
                ),
                mitigation="Connect directly through an officially supported MCP client.",
            ),
            SecurityConsideration(
                severity="medium",
                title="Write-to-canvas modification risk",
                description=(
                    "Remote tools can modify design assets in files authorized during OAuth."
                ),
                mitigation=(
                    "Review OAuth permissions carefully and verify agent actions before editing "
                    "shared production design systems."
                ),
            ),
        ],
        documentation_links=[
            DocumentationLink(
                label="Figma Developer Docs — MCP Server",
                url="https://developers.figma.com/docs/figma-mcp-server/",
            ),
        ],
        missing_information=[
            "Confirm which approved MCP client will perform the browser OAuth flow.",
        ],
        notes=[
            "Official remote MCP server uses OAuth; no static personal access token env var is required.",
            "Plan tier determines tool call quota limits.",
        ],
    ),
    "linear": VerifiedSetupMetadata(
        server_key="linear",
        installation_method="remote",
        installation_target="https://mcp.linear.app/mcp",
        installation_method_verified=True,
        transport="streamable-http",
        runtime="remote",
        prerequisites=[
            SetupPrerequisite(
                name="Linear workspace account",
                type="account",
                required=True,
                description=(
                    "Interactive clients authenticate via OAuth 2.1 with dynamic client "
                    "registration; headless agents may use a Linear API key as a Bearer header."
                ),
            ),
            SetupPrerequisite(
                name="HTTPS access to mcp.linear.app",
                type="network",
                required=True,
                description=(
                    "Outbound HTTPS access to https://mcp.linear.app/mcp (or "
                    "https://mcp.linear.app/mcp/readonly for read-only access)."
                ),
            ),
        ],
        runtime_dependencies=[],
        configuration_fields=[
            ConfigFieldSpec(
                key="endpoint_url",
                label="Linear Remote MCP URL",
                field_type="url",
                required=True,
                default_value="https://mcp.linear.app/mcp",
                description=(
                    "Use https://mcp.linear.app/mcp/readonly to limit the agent strictly "
                    "to read operations."
                ),
            ),
            ConfigFieldSpec(
                key="read_only_endpoint",
                label="Use Read-Only Endpoint",
                field_type="boolean",
                required=False,
                default_value=True,
                description="Prefer /mcp/readonly when creating or updating issues is not required.",
            ),
        ],
        required_env_vars=[],
        required_permissions=[
            PermissionItem(
                scope="linear:workspace_issues_read_write",
                risk_level="medium",
                description=(
                    "Read (and on /mcp, create/update) issues, projects, and comments under "
                    "the authorized Linear account or API key."
                ),
                requires_explicit_review=True,
            ),
        ],
        security_considerations=[
            SecurityConsideration(
                severity="medium",
                title="Write access to workspace issues and projects",
                description=(
                    "The default /mcp endpoint lets the agent create and modify issues, "
                    "comments, and projects using the user's permissions."
                ),
                mitigation=(
                    "Use https://mcp.linear.app/mcp/readonly (and a read-only API key for "
                    "headless agents) whenever write actions are unnecessary."
                ),
            ),
        ],
        documentation_links=[
            DocumentationLink(
                label="Linear MCP Documentation",
                url="https://linear.app/docs/mcp",
            ),
        ],
        missing_information=[
            "Confirm whether interactive OAuth 2.1 or a headless Bearer API key will be used.",
        ],
        notes=[
            "Legacy SSE endpoint https://mcp.linear.app/sse is deprecated; use Streamable HTTP.",
            "Linear's remote server does not mandate a specific client-side env var name for Bearer auth.",
        ],
    ),
    "notion-remote": VerifiedSetupMetadata(
        server_key="notion-remote",
        installation_method="remote",
        installation_target="https://mcp.notion.com/mcp",
        installation_method_verified=True,
        transport="streamable-http",
        runtime="remote",
        prerequisites=[
            SetupPrerequisite(
                name="Notion workspace account",
                type="account",
                required=True,
                description="Remote hosted server uses OAuth sign-in per workspace.",
            ),
            SetupPrerequisite(
                name="HTTPS access to mcp.notion.com",
                type="network",
                required=True,
                description="Outbound HTTPS connectivity to https://mcp.notion.com/mcp.",
            ),
        ],
        runtime_dependencies=[],
        configuration_fields=[
            ConfigFieldSpec(
                key="endpoint_url",
                label="Notion Remote MCP URL",
                field_type="url",
                required=True,
                default_value="https://mcp.notion.com/mcp",
                description="Official hosted Notion remote MCP endpoint.",
            ),
        ],
        required_env_vars=[],
        required_permissions=[
            PermissionItem(
                scope="notion:workspace_oauth",
                risk_level="medium",
                description="Access Notion content scoped by the OAuth authorization flow.",
                requires_explicit_review=True,
            ),
        ],
        security_considerations=[
            SecurityConsideration(
                severity="medium",
                title="Workspace data exposure via OAuth scope",
                description=(
                    "Granting broad workspace access may expose internal notes or sensitive "
                    "documents to the agent context."
                ),
                mitigation=(
                    "Review authorized workspace permissions during OAuth sign-in and prefer "
                    "scoped integration access where finer page control is needed."
                ),
            ),
        ],
        documentation_links=[
            DocumentationLink(
                label="Notion MCP Documentation",
                url="https://developers.notion.com/docs/mcp",
            ),
        ],
        missing_information=[
            "Confirm whether the user prefers Notion's hosted remote OAuth server or the self-hosted npm package.",
        ],
        notes=[
            "Official hosted Notion MCP server uses OAuth instead of static environment tokens.",
        ],
    ),
    "@notionhq/notion-mcp-server": VerifiedSetupMetadata(
        server_key="@notionhq/notion-mcp-server",
        installation_method="npm",
        installation_target="@notionhq/notion-mcp-server",
        installation_method_verified=True,
        transport="stdio",
        runtime="node",
        prerequisites=[
            SetupPrerequisite(
                name="Node.js / npm (npx)",
                type="runtime",
                required=True,
                description="Required to run @notionhq/notion-mcp-server locally via npx.",
            ),
            SetupPrerequisite(
                name="Notion internal integration",
                type="account",
                required=True,
                description=(
                    "Create an internal integration in Notion Integrations and explicitly share "
                    "target pages/databases with it using 'Connect to'."
                ),
            ),
        ],
        runtime_dependencies=["node", "npx"],
        configuration_fields=[],
        required_env_vars=[
            EnvVarRequirement(
                name="NOTION_TOKEN",
                description=(
                    "Notion internal integration token (recommended simple option). Supply in "
                    "local execution only."
                ),
                required=False,
                is_secret=True,
            ),
            EnvVarRequirement(
                name="OPENAPI_MCP_HEADERS",
                description=(
                    "Alternative JSON header string with Authorization Bearer token and "
                    "Notion-Version header when a client does not pass NOTION_TOKEN."
                ),
                required=False,
                is_secret=True,
            ),
        ],
        required_permissions=[
            PermissionItem(
                scope="notion:connected_pages_and_databases",
                risk_level="medium",
                description="Access only the Notion pages and databases explicitly connected to the integration.",
                requires_explicit_review=True,
            ),
        ],
        security_considerations=[
            SecurityConsideration(
                severity="medium",
                title="Integration token exposure and page over-sharing",
                description=(
                    "Connecting sensitive pages or exposing NOTION_TOKEN / OPENAPI_MCP_HEADERS "
                    "risks unauthorized workspace access."
                ),
                mitigation=(
                    "Connect only required pages/databases to the integration and supply tokens "
                    "exclusively via secure local secret storage."
                ),
            ),
        ],
        documentation_links=[
            DocumentationLink(
                label="Official npm package (@notionhq/notion-mcp-server)",
                url="https://www.npmjs.com/package/@notionhq/notion-mcp-server",
            ),
            DocumentationLink(
                label="Notion MCP Documentation",
                url="https://developers.notion.com/docs/mcp",
            ),
            DocumentationLink(
                label="Notion Integrations Portal",
                url="https://www.notion.so/profile/integrations",
            ),
        ],
        missing_information=[
            "Specify whether authentication will supply NOTION_TOKEN or OPENAPI_MCP_HEADERS during local execution.",
        ],
        notes=[
            "Either NOTION_TOKEN or OPENAPI_MCP_HEADERS must be provided at execution time.",
            "Alternative: Notion also provides a hosted OAuth endpoint at https://mcp.notion.com/mcp.",
        ],
    ),
}

_PROFILE_MATCHERS: list[tuple[str, tuple[str, ...]]] = [
    (
        "@modelcontextprotocol/server-github",
        ("@modelcontextprotocol/server-github",),
    ),
    (
        "github-mcp-server",
        ("github/github-mcp-server", "ghcr.io/github/github-mcp-server", "github-mcp-server", "api.githubcopilot.com/mcp"),
    ),
    (
        "@modelcontextprotocol/server-filesystem",
        ("@modelcontextprotocol/server-filesystem", "server-filesystem"),
    ),
    (
        "@modelcontextprotocol/server-postgres",
        ("@modelcontextprotocol/server-postgres", "server-postgres"),
    ),
    (
        "mcp-server-sqlite",
        ("mcp-server-sqlite", "@modelcontextprotocol/server-sqlite", "server-sqlite"),
    ),
    (
        "figma",
        ("mcp.figma.com", "figma-mcp", "figma/mcp", "com.figma"),
    ),
    (
        "linear",
        ("mcp.linear.app", "linear-mcp", "linear/mcp", "app.linear"),
    ),
    (
        "@notionhq/notion-mcp-server",
        ("@notionhq/notion-mcp-server", "notion-mcp-server"),
    ),
    (
        "notion-remote",
        ("mcp.notion.com", "notion/mcp"),
    ),
]


def _match_profile(server_meta: Mapping[str, Any], target: str) -> VerifiedSetupMetadata | None:
    haystack_parts = [
        target,
        _clean_text(server_meta.get("package_name")),
        _clean_text(server_meta.get("registry_identifier")),
        _clean_text(server_meta.get("name")),
        _clean_text(server_meta.get("repository_url")),
        _clean_text(server_meta.get("documentation_url")),
        _clean_text(server_meta.get("source_url")),
    ]
    haystack = " ".join(part.lower() for part in haystack_parts if part)
    if not haystack:
        return None

    for profile_key, fragments in _PROFILE_MATCHERS:
        if any(fragment in haystack for fragment in fragments):
            return VERIFIED_SERVER_PROFILES[profile_key]
    return None


def _collect_meta_doc_links(
    server_meta: Mapping[str, Any],
    base_links: list[DocumentationLink],
) -> list[DocumentationLink]:
    seen_urls = {link.url for link in base_links}
    links = list(base_links)
    for field, label in (
        ("documentation_url", "Documentation"),
        ("repository_url", "Source Repository"),
        ("source_url", "Source Reference"),
    ):
        safe_url = validate_doc_url(server_meta.get(field))
        if safe_url and safe_url not in seen_urls:
            seen_urls.add(safe_url)
            links.append(DocumentationLink(label=label, url=safe_url))
    return links


def _default_prerequisites_for_method(
    method: InstallationMethod,
) -> tuple[list[SetupPrerequisite], list[str]]:
    if method == "npm":
        return (
            [
                SetupPrerequisite(
                    name="Node.js / npm (npx)",
                    type="runtime",
                    required=True,
                    description="Required to run npm-based MCP packages.",
                ),
            ],
            ["node", "npx"],
        )
    if method == "pypi":
        return (
            [
                SetupPrerequisite(
                    name="Python / uvx or pip",
                    type="runtime",
                    required=True,
                    description="Required to run PyPI-based MCP packages.",
                ),
            ],
            ["python"],
        )
    if method == "docker":
        return (
            [
                SetupPrerequisite(
                    name="Docker Engine",
                    type="runtime",
                    required=True,
                    description="Required to run OCI/Docker-based MCP server images.",
                ),
            ],
            ["docker"],
        )
    if method == "remote":
        return (
            [
                SetupPrerequisite(
                    name="Outbound HTTPS network access",
                    type="network",
                    required=True,
                    description="Required to reach the hosted remote MCP endpoint.",
                ),
            ],
            [],
        )
    return ([], [])


def _default_permissions_from_capabilities(
    capabilities: Any,
) -> list[PermissionItem]:
    if not isinstance(capabilities, list):
        return []
    mapping: dict[str, tuple[str, str, str]] = {
        "file_access": ("filesystem:unspecified", "high", "Server declares file access capability; exact path scope must be reviewed."),
        "database": ("database:unspecified", "high", "Server declares database capability; enforce least-privilege read-only credentials."),
        "source_code_management": ("vcs:unspecified", "high", "Server declares source code management capability; verify repository token scope."),
        "issue_tracking": ("issues:unspecified", "medium", "Server declares issue tracking capability; review read/write scope."),
        "documentation": ("docs:unspecified", "medium", "Server declares documentation capability; review accessible spaces/pages."),
        "design_integration": ("design:unspecified", "medium", "Server declares design integration capability; review workspace access."),
        "team_communication": ("messaging:unspecified", "high", "Server declares communication capability; review channels and send permissions."),
        "deployment": ("deployment:unspecified", "high", "Server declares deployment capability; enforce explicit human review."),
        "browser_automation": ("browser:automation", "high", "Server declares browser automation capability; review target origins and auth."),
        "web_search": ("network:web_search", "low", "Server declares web search capability."),
    }
    items: list[PermissionItem] = []
    seen_scopes: set[str] = set()
    for cap in capabilities:
        if not isinstance(cap, str):
            continue
        spec = mapping.get(cap.strip().lower())
        if not spec or spec[0] in seen_scopes:
            continue
        scope, risk, desc = spec
        seen_scopes.add(scope)
        items.append(
            PermissionItem(
                scope=scope,
                risk_level=risk,  # type: ignore[arg-type]
                description=desc,
                requires_explicit_review=(risk in {"medium", "high"}),
            )
        )
    return items


class SetupMetadataResearcher:
    """Builds strictly validated, honest ``VerifiedSetupMetadata`` for an MCP server."""

    def research(self, server_meta: Mapping[str, Any]) -> VerifiedSetupMetadata:
        """Research setup metadata from registry fields and curated verified profiles.

        Never fabricates package identifiers, environment variable names, or
        documentation URLs. Unverified gaps are reported explicitly in
        ``missing_information``.
        """
        method, target, is_verified = extract_verified_install_method(server_meta)
        raw_transport = _clean_text(server_meta.get("transport")).lower()
        raw_runtime = _clean_text(server_meta.get("runtime")).lower()
        server_key = (
            _clean_text(server_meta.get("registry_identifier"))
            or _clean_text(server_meta.get("package_name"))
            or _clean_text(server_meta.get("name"))
            or "unknown-mcp-server"
        )

        profile = _match_profile(server_meta, target)
        if profile is not None:
            resolved_method = method if is_verified else profile.installation_method
            resolved_target = target if is_verified else profile.installation_target
            resolved_verified = is_verified or profile.installation_method_verified
            resolved_runtime = (
                _METHOD_TO_RUNTIME[resolved_method]
                if resolved_method != "unknown"
                else (raw_runtime or profile.runtime)
            )
            resolved_transport = raw_transport or profile.transport
            doc_links = _collect_meta_doc_links(server_meta, profile.documentation_links)
            missing = list(profile.missing_information)
            notes = list(profile.notes)
            if not is_verified and profile.installation_method_verified:
                notes.append(
                    "Installation method matched from curated documentation-verified profile."
                )

            return VerifiedSetupMetadata(
                server_key=server_key,
                installation_method=resolved_method,
                installation_target=resolved_target,
                installation_method_verified=resolved_verified,
                transport=resolved_transport,
                runtime=resolved_runtime,
                prerequisites=list(profile.prerequisites),
                runtime_dependencies=list(profile.runtime_dependencies),
                configuration_fields=list(profile.configuration_fields),
                required_env_vars=list(profile.required_env_vars),
                required_permissions=list(profile.required_permissions),
                security_considerations=list(profile.security_considerations),
                documentation_links=doc_links,
                missing_information=missing,
                notes=notes,
            )

        # Conservative fallback for servers without a curated verified profile.
        prerequisites, runtime_deps = _default_prerequisites_for_method(method)
        permissions = _default_permissions_from_capabilities(server_meta.get("capabilities"))
        doc_links = _collect_meta_doc_links(server_meta, [])
        missing: list[str] = []
        notes: list[str] = []
        security: list[SecurityConsideration] = []

        if not is_verified:
            missing.append(
                "Verified installation method and package/endpoint identifier could not be confirmed from registry metadata."
            )
        missing.append(
            "Required environment variable names and authentication requirements have not been verified against official documentation."
        )
        if not permissions:
            missing.append("Required permissions and access scopes must be confirmed before execution.")
        if not doc_links:
            missing.append("Official documentation or source repository URL is missing.")

        if not is_verified:
            security.append(
                SecurityConsideration(
                    severity="high",
                    title="Unverified installation source",
                    description=(
                        "No verified npm, PyPI, Docker/OCI, or HTTPS remote MCP target was found "
                        "in the server metadata."
                    ),
                    mitigation=(
                        "Verify the official package identifier or remote URL manually before "
                        "approving this plan."
                    ),
                )
            )
        security.append(
            SecurityConsideration(
                severity="medium",
                title="Unreviewed server metadata",
                description=(
                    "This server does not have a curated verified setup profile. Permissions, "
                    "arguments, and credential requirements may be incomplete."
                ),
                mitigation=(
                    "Review the linked official documentation and supply any secrets only in "
                    "Local Agent execution."
                ),
            )
        )

        notes.append(
            "No curated profile matched; no environment variable names or installation commands were invented."
        )

        resolved_runtime = (
            _METHOD_TO_RUNTIME[method] if method != "unknown" else (raw_runtime or "unknown")
        )
        resolved_transport = raw_transport or (
            "streamable-http" if method == "remote" else "unknown"
        )

        return VerifiedSetupMetadata(
            server_key=server_key,
            installation_method=method,
            installation_target=target,
            installation_method_verified=is_verified,
            transport=resolved_transport,
            runtime=resolved_runtime,
            prerequisites=prerequisites,
            runtime_dependencies=runtime_deps,
            configuration_fields=[],
            required_env_vars=[],
            required_permissions=permissions,
            security_considerations=security,
            documentation_links=doc_links,
            missing_information=missing,
            notes=notes,
        )
