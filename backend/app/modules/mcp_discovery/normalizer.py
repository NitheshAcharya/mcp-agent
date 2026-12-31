"""Normalization and safety validation for Official MCP Registry v0.1 entries."""

import re
from typing import Any
from urllib.parse import urlsplit

from app.modules.mcp_discovery.schemas import (
    CategoryType,
    DiscoveredServer,
    RuntimeType,
    TransportType,
    VerifiedStatus,
)

_OFFICIAL_META_KEY = "io.modelcontextprotocol.registry/official"
_MAX_URL_LENGTH = 500
_MAX_DESCRIPTION_LENGTH = 1000
_MAX_METADATA_ITEMS = 5
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_URL_RE = re.compile(r"https?://\S+|\b(?:github|gitlab|bitbucket)\.(?:com|org)/\S+", re.IGNORECASE)

_REGISTRY_TYPE_TO_RUNTIME: dict[str, RuntimeType] = {
    "npm": "node",
    "pypi": "python",
    "oci": "docker",
    "docker": "docker",
    "nuget": "binary",
    "mcpb": "binary",
    "homebrew": "binary",
}

_TRANSPORT_MAP: dict[str, TransportType] = {
    "stdio": "stdio",
    "sse": "http-sse",
    "http-sse": "http-sse",
    "streamable-http": "streamable-http",
}

_CATEGORY_PATTERNS: list[tuple[CategoryType, re.Pattern[str]]] = [
    (
        "Database",
        re.compile(
            r"\b(postgres|postgresql|mysql|sqlite|mongodb|redis|supabase|sql|"
            r"database|databases|duckdb|clickhouse|bigquery|snowflake|dynamodb|neo4j|prisma)\b"
        ),
    ),
    (
        "Design",
        re.compile(
            r"\b(figma|design token|design tokens|design system|storybook|sketch|"
            r"penpot|framer|excalidraw|wireframe)\b"
        ),
    ),
    (
        "Productivity",
        re.compile(
            r"\b(notion|confluence|jira|linear|slack|discord|calendar|email|gmail|"
            r"outlook|airtable|asana|trello|todoist|spreadsheet|google drive|zapier)\b"
        ),
    ),
]

_SCM_PATTERN = re.compile(
    r"\b("
    r"pull requests?|merge requests?|"
    r"(?:github|gitlab|bitbucket|git)\s+(?:mcp|server|integration|client|cli|api|tools?)|"
    r"git\s+(?:repos?(?:itory|itories)?|operations?|diff|log|status|commits?)|"
    r"github\s+(?:issues?|repos?(?:itory|itories)?|actions?|pull requests?)|"
    r"gitlab\s+(?:issues?|repos?(?:itory|itories)?|pipelines?)|"
    r"bitbucket\s+(?:repos?(?:itory|itories)?)|"
    r"source control|version control|code reviews?|repository management|"
    r"branch(?:es|ing)?|"
    r"commits?(?!\s+(?:a\s+)?transactions?\b)"
    r")\b"
)

_CAPABILITY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "source_code_management",
        _SCM_PATTERN,
    ),
    (
        "database",
        re.compile(
            r"\b(postgres|postgresql|mysql|sqlite|mongodb|redis|supabase|sql|"
            r"database|databases|schema|duckdb|bigquery)\b"
        ),
    ),
    (
        "design_integration",
        re.compile(r"\b(figma|design token|design tokens|design system|storybook|penpot|sketch)\b"),
    ),
    (
        "issue_tracking",
        re.compile(r"\b(issue|issues|linear|jira|ticket|tickets|bugzilla|asana|trello)\b"),
    ),
    (
        "documentation",
        re.compile(r"\b(notion|docs|documentation|confluence|wiki|markdown)\b"),
    ),
    (
        "team_communication",
        re.compile(r"\b(slack|discord|chat|email|gmail|outlook|messaging)\b"),
    ),
    (
        "file_access",
        re.compile(r"\b(file|files|filesystem|file system|directory|directories)\b"),
    ),
    (
        "ci_cd_monitoring",
        re.compile(r"\b(ci/cd|cicd|workflow|workflows|pipeline|pipelines|github actions|actions)\b"),
    ),
    (
        "web_search",
        re.compile(r"\b(web search|search|tavily|brave search|exa|perplexity)\b"),
    ),
    (
        "browser_automation",
        re.compile(r"\b(browser|playwright|puppeteer|selenium|headless)\b"),
    ),
    (
        "deployment",
        re.compile(
            r"\b(deploy|deployment|deployments|docker|kubernetes|k8s|vercel|netlify|terraform)\b"
        ),
    ),
]


def validate_external_url(url: Any) -> str:
    """Return ``url`` if it is a safe HTTP(S) URL with a hostname, else ``""``."""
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


def _clean_text(value: Any, max_length: int = _MAX_DESCRIPTION_LENGTH) -> str:
    if not isinstance(value, str):
        return ""
    cleaned = _CONTROL_CHAR_RE.sub(" ", value)
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > max_length:
        return cleaned[: max_length - 3].rstrip() + "..."
    return cleaned


def _humanize_identifier(identifier: str) -> str:
    tail = identifier.rsplit("/", 1)[-1]
    if "." in tail and "/" not in identifier:
        tail = tail.rsplit(".", 1)[-1]
    cleaned = re.sub(r"[-_]+", " ", tail).strip()
    if not cleaned:
        return identifier
    return " ".join(word if word.isupper() else word.capitalize() for word in cleaned.split())


def _extract_packages(raw_packages: Any) -> list[dict[str, str]]:
    if not isinstance(raw_packages, list):
        return []
    packages: list[dict[str, str]] = []
    for pkg in raw_packages[:_MAX_METADATA_ITEMS]:
        if not isinstance(pkg, dict):
            continue
        transport_obj = pkg.get("transport")
        transport_type = ""
        if isinstance(transport_obj, dict):
            transport_type = _clean_text(transport_obj.get("type"), max_length=64).lower()
        packages.append(
            {
                "registry_type": _clean_text(pkg.get("registryType"), max_length=64).lower(),
                "identifier": _clean_text(pkg.get("identifier"), max_length=256),
                "version": _clean_text(pkg.get("version"), max_length=64),
                "runtime_hint": _clean_text(pkg.get("runtimeHint"), max_length=64),
                "transport_type": transport_type,
            }
        )
    return packages


def _extract_remotes(raw_remotes: Any) -> list[dict[str, str]]:
    if not isinstance(raw_remotes, list):
        return []
    remotes: list[dict[str, str]] = []
    for remote in raw_remotes[:_MAX_METADATA_ITEMS]:
        if not isinstance(remote, dict):
            continue
        remote_type = _clean_text(remote.get("type"), max_length=64).lower()
        safe_url = validate_external_url(remote.get("url"))
        entry: dict[str, str] = {"type": remote_type}
        if safe_url:
            entry["url"] = safe_url
        remotes.append(entry)
    return remotes


def _derive_runtime(packages: list[dict[str, str]], remotes: list[dict[str, str]]) -> RuntimeType:
    if packages:
        reg_type = packages[0].get("registry_type", "")
        return _REGISTRY_TYPE_TO_RUNTIME.get(reg_type, "binary")
    if remotes:
        return "remote"
    return "binary"


def _derive_transport(
    packages: list[dict[str, str]],
    remotes: list[dict[str, str]],
    runtime: RuntimeType,
) -> TransportType:
    if packages:
        raw_transport = packages[0].get("transport_type", "")
        if raw_transport in _TRANSPORT_MAP:
            return _TRANSPORT_MAP[raw_transport]
    if remotes:
        raw_transport = remotes[0].get("type", "")
        if raw_transport in _TRANSPORT_MAP:
            return _TRANSPORT_MAP[raw_transport]
    return "streamable-http" if runtime == "remote" else "stdio"


def _derive_category(text: str) -> CategoryType:
    lowered = text.lower()
    for category, pattern in _CATEGORY_PATTERNS:
        if pattern.search(lowered):
            return category
    return "Development"


def _extract_capabilities(text: str, *, scm_text: str | None = None) -> list[str]:
    lowered = text.lower()
    scm_lowered = _URL_RE.sub(" ", (text if scm_text is None else scm_text).lower())
    capabilities: list[str] = []
    for capability, pattern in _CAPABILITY_PATTERNS:
        target = scm_lowered if capability == "source_code_management" else lowered
        if pattern.search(target):
            capabilities.append(capability)
    return capabilities


def normalize_registry_entry(entry: Any) -> DiscoveredServer | None:
    """Normalize a single Official MCP Registry v0.1 entry into a ``DiscoveredServer``.

    Returns ``None`` for malformed entries, missing ``server.name``, or non-active
    statuses such as ``deleted``.
    """
    if not isinstance(entry, dict):
        return None

    server = entry.get("server")
    if not isinstance(server, dict):
        return None

    registry_identifier = _clean_text(server.get("name"), max_length=256)
    if not registry_identifier:
        return None

    meta = entry.get("_meta")
    official_meta = meta.get(_OFFICIAL_META_KEY) if isinstance(meta, dict) else None
    if not isinstance(official_meta, dict):
        official_meta = {}

    status = _clean_text(official_meta.get("status") or "active", max_length=32).lower()
    if status not in {"active", "deprecated"}:
        return None
    is_latest = bool(official_meta.get("isLatest", True))

    title = _clean_text(server.get("title"), max_length=160)
    name = title or _humanize_identifier(registry_identifier)
    description = _clean_text(server.get("description"), max_length=_MAX_DESCRIPTION_LENGTH)
    version = _clean_text(server.get("version"), max_length=64)

    repository = server.get("repository")
    repository_url = ""
    if isinstance(repository, dict):
        repository_url = validate_external_url(repository.get("url"))

    documentation_url = validate_external_url(server.get("websiteUrl"))
    source_url = repository_url or documentation_url

    packages = _extract_packages(server.get("packages"))
    remotes = _extract_remotes(server.get("remotes"))

    primary_package_id = packages[0].get("identifier", "") if packages else ""
    package_name = primary_package_id or registry_identifier

    runtime = _derive_runtime(packages, remotes)
    transport = _derive_transport(packages, remotes, runtime)

    combined_text = " ".join(part for part in (registry_identifier, title, description) if part)
    functional_text = " ".join(part for part in (title, description) if part)
    category = _derive_category(combined_text)
    capabilities = _extract_capabilities(combined_text, scm_text=functional_text)

    if status == "deprecated":
        verified_status: VerifiedStatus = "deprecated"
    elif status == "active" and (repository_url or primary_package_id):
        verified_status = "community"
    else:
        verified_status = "unverified"

    install_metadata: dict[str, Any] = {
        "packages": packages,
        "remotes": remotes,
        "has_packages": bool(packages),
        "has_remotes": bool(remotes),
    }
    published_at = _clean_text(official_meta.get("publishedAt"), max_length=64)
    updated_at = _clean_text(official_meta.get("updatedAt"), max_length=64)
    if published_at:
        install_metadata["published_at"] = published_at
    if updated_at:
        install_metadata["updated_at"] = updated_at

    return DiscoveredServer(
        registry_identifier=registry_identifier,
        name=name,
        description=description,
        package_name=package_name,
        runtime=runtime,
        transport=transport,
        repository_url=repository_url,
        documentation_url=documentation_url,
        source_url=source_url,
        version=version,
        category=category,
        capabilities=capabilities,
        install_metadata=install_metadata,
        registry_source="official_mcp_registry",
        verified_status=verified_status,
        is_latest=is_latest,
        status=status,
    )


def _completeness_score(server: DiscoveredServer) -> tuple[int, ...]:
    return (
        int(server.is_latest),
        int(server.status == "active"),
        int(bool(server.repository_url)),
        int(bool(server.documentation_url)),
        int(server.package_name != server.registry_identifier),
        len(server.capabilities),
        len(server.description),
    )


def deduplicate_servers(servers: list[DiscoveredServer]) -> list[DiscoveredServer]:
    """Deduplicate discovered servers by lowercase ``registry_identifier``.

    Prefers entries marked ``is_latest=True``, active status, and richer metadata.
    Preserves first-seen ordering.
    """
    selected: list[DiscoveredServer] = []
    index_by_id: dict[str, int] = {}

    for server in servers:
        key = server.registry_identifier.strip().lower()
        existing_idx = index_by_id.get(key)
        if existing_idx is None:
            index_by_id[key] = len(selected)
            selected.append(server)
            continue
        if _completeness_score(server) > _completeness_score(selected[existing_idx]):
            selected[existing_idx] = server

    return selected
