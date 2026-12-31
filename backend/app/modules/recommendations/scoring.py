"""Deterministic, transparent scoring helpers for MCP server recommendations.

All functions in this module are pure, perform zero network or database I/O,
and accept plain mappings or arbitrary objects via duck-typing.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9.+_-]*", re.IGNORECASE)
_SEPARATOR_RE = re.compile(r"[\s_\-/.,:;()\[\]{}|]+")

_STOP_WORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "api",
        "app",
        "application",
        "are",
        "as",
        "at",
        "be",
        "build",
        "building",
        "by",
        "can",
        "for",
        "from",
        "get",
        "has",
        "have",
        "in",
        "integration",
        "integrations",
        "into",
        "is",
        "it",
        "list",
        "mcp",
        "my",
        "need",
        "needs",
        "of",
        "on",
        "or",
        "project",
        "server",
        "servers",
        "service",
        "services",
        "support",
        "that",
        "the",
        "this",
        "to",
        "tool",
        "tools",
        "use",
        "using",
        "want",
        "web",
        "with",
        "your",
    }
)

_CAPABILITY_FILLER_TOKENS: frozenset[str] = frozenset(
    {
        "a",
        "access",
        "an",
        "and",
        "api",
        "automation",
        "create",
        "edit",
        "for",
        "get",
        "in",
        "integration",
        "list",
        "manage",
        "management",
        "mcp",
        "of",
        "read",
        "server",
        "service",
        "support",
        "the",
        "to",
        "tool",
        "tools",
        "update",
        "with",
        "write",
    }
)

_TOO_GENERIC_SINGLE_TOKENS: frozenset[str] = frozenset(
    {
        "app",
        "build",
        "check",
        "cloud",
        "code",
        "data",
        "file",
        "query",
        "run",
        "search",
        "sync",
        "system",
        "ui",
        "user",
        "view",
        "web",
    }
)

# Conservative canonical token aliases used only for capability matching.
_CAPABILITY_TOKEN_ALIASES: dict[str, str] = {
    "postgres": "postgresql",
    "psql": "postgresql",
    "db": "database",
    "dbs": "database",
    "databases": "database",
    "repo": "repository",
    "repos": "repository",
    "repositories": "repository",
    "prs": "pull_request",
    "doc": "documentation",
    "docs": "documentation",
    "schemas": "schema",
    "queries": "query",
    "querying": "query",
    "issues": "issue",
    "designs": "design",
    "tokens": "token",
    "files": "file",
    "workflows": "workflow",
    "deployments": "deployment",
    "containers": "container",
    "messages": "message",
    "tickets": "ticket",
    "branches": "branch",
    "commits": "commit",
    "tables": "table",
    "records": "record",
    "pages": "page",
    "components": "component",
    "inspections": "inspection",
}

# Multi-word phrase normalizations applied before tokenizing capabilities.
_CAPABILITY_PHRASE_ALIASES: tuple[tuple[str, str], ...] = (
    ("pull requests", "pull_request"),
    ("pull request", "pull_request"),
    ("version control", "source_control"),
    ("file system", "filesystem"),
    ("design tokens", "design_token"),
    ("design token", "design_token"),
    ("ci cd", "cicd"),
)

# Explicit technology mention aliases for word-boundary compatibility matching.
_TECHNOLOGY_ALIASES: dict[str, frozenset[str]] = {
    "postgresql": frozenset({"postgresql", "postgres", "psql"}),
    "postgres": frozenset({"postgresql", "postgres", "psql"}),
    "mysql": frozenset({"mysql"}),
    "sqlite": frozenset({"sqlite"}),
    "mongodb": frozenset({"mongodb", "mongo"}),
    "mongo": frozenset({"mongodb", "mongo"}),
    "redis": frozenset({"redis"}),
    "supabase": frozenset({"supabase"}),
    "firebase": frozenset({"firebase"}),
    "graphql": frozenset({"graphql"}),
    "prisma": frozenset({"prisma"}),
    "github": frozenset({"github"}),
    "gitlab": frozenset({"gitlab"}),
    "bitbucket": frozenset({"bitbucket"}),
    "figma": frozenset({"figma"}),
    "linear": frozenset({"linear"}),
    "jira": frozenset({"jira"}),
    "notion": frozenset({"notion"}),
    "slack": frozenset({"slack"}),
    "discord": frozenset({"discord"}),
    "sentry": frozenset({"sentry"}),
    "stripe": frozenset({"stripe"}),
    "docker": frozenset({"docker"}),
    "kubernetes": frozenset({"kubernetes", "k8s"}),
    "k8s": frozenset({"kubernetes", "k8s"}),
    "terraform": frozenset({"terraform"}),
    "playwright": frozenset({"playwright"}),
    "puppeteer": frozenset({"puppeteer"}),
    "elasticsearch": frozenset({"elasticsearch"}),
    "snowflake": frozenset({"snowflake"}),
    "bigquery": frozenset({"bigquery"}),
    "aws": frozenset({"aws", "amazon web services"}),
    "gcp": frozenset({"gcp", "google cloud"}),
    "azure": frozenset({"azure"}),
    "cloudflare": frozenset({"cloudflare"}),
    "vercel": frozenset({"vercel"}),
    "netlify": frozenset({"netlify"}),
    "confluence": frozenset({"confluence"}),
    "trello": frozenset({"trello"}),
    "asana": frozenset({"asana"}),
    "airtable": frozenset({"airtable"}),
    "hubspot": frozenset({"hubspot"}),
    "salesforce": frozenset({"salesforce"}),
    "twilio": frozenset({"twilio"}),
    "sendgrid": frozenset({"sendgrid"}),
    "datadog": frozenset({"datadog"}),
    "grafana": frozenset({"grafana"}),
    "prometheus": frozenset({"prometheus"}),
    "opentelemetry": frozenset({"opentelemetry", "otel"}),
    "openapi": frozenset({"openapi", "swagger"}),
    "swagger": frozenset({"openapi", "swagger"}),
}

# Generic UI/frontend/build frameworks excluded from MCP technology compatibility
# so they never count as compatibility proof for unrelated MCP servers.
EXCLUDED_COMPATIBILITY_TECHNOLOGIES: frozenset[str] = frozenset(
    {
        "alpine",
        "alpinejs",
        "angular",
        "angularjs",
        "astro",
        "bootstrap",
        "css",
        "css3",
        "esbuild",
        "gatsby",
        "html",
        "html5",
        "jquery",
        "less",
        "mui",
        "next",
        "nextjs",
        "next.js",
        "nuxt",
        "nuxtjs",
        "nuxt.js",
        "parcel",
        "react",
        "reactjs",
        "react.js",
        "redux",
        "remix",
        "sass",
        "scss",
        "solid",
        "solidjs",
        "svelte",
        "sveltekit",
        "tailwind",
        "tailwindcss",
        "vite",
        "vue",
        "vuejs",
        "vue.js",
        "webpack",
        "zustand",
    }
)

_VERIFICATION_COMPLETENESS_CREDIT: dict[str, float] = {
    "verified": 1.0,
    "community": 0.7,
    "unverified": 0.35,
    "deprecated": 0.0,
}


@dataclass(frozen=True)
class ScoringWeights:
    """Configurable component weights for transparent recommendation scoring."""

    capability_relevance: float = 40.0
    integration_category_relevance: float = 20.0
    description_relevance: float = 15.0
    technology_compatibility: float = 15.0
    metadata_completeness: float = 10.0

    def __post_init__(self) -> None:
        for name, value in self.as_dict().items():
            if not math.isfinite(value) or value < 0.0:
                raise ValueError(f"Weight '{name}' must be a finite non-negative number.")
        if self.total() <= 0.0:
            raise ValueError("Total scoring weights must be greater than 0.")

    def total(self) -> float:
        """Return the sum of all configured component weights."""
        return (
            self.capability_relevance
            + self.integration_category_relevance
            + self.description_relevance
            + self.technology_compatibility
            + self.metadata_completeness
        )

    def as_dict(self) -> dict[str, float]:
        """Return weights as a plain dictionary for transparent breakdowns."""
        return {
            "capability_relevance": float(self.capability_relevance),
            "integration_category_relevance": float(self.integration_category_relevance),
            "description_relevance": float(self.description_relevance),
            "technology_compatibility": float(self.technology_compatibility),
            "metadata_completeness": float(self.metadata_completeness),
        }


class ScoreBreakdown(BaseModel):
    """Per-component score breakdown exposed for every recommendation."""

    capability_relevance: float
    integration_category_relevance: float
    description_relevance: float
    technology_compatibility: float
    metadata_completeness: float
    total_score: float = Field(ge=0.0, le=100.0)
    weights: dict[str, float]


@dataclass
class ScoringConfig:
    """Configuration controlling scoring weights, thresholds, and result size."""

    weights: ScoringWeights = field(default_factory=ScoringWeights)
    min_score_threshold: float = 25.0
    max_recommendations: int = 12

    def __post_init__(self) -> None:
        if not math.isfinite(self.min_score_threshold) or self.min_score_threshold < 0.0:
            raise ValueError("min_score_threshold must be a finite non-negative number.")
        if self.max_recommendations < 0:
            raise ValueError("max_recommendations must be non-negative.")


def get_field(obj: Mapping[str, Any] | Any, *names: str, default: Any = None) -> Any:
    """Read the first non-None attribute or mapping key from a duck-typed object."""
    if isinstance(obj, Mapping):
        for name in names:
            if name in obj and obj[name] is not None:
                return obj[name]
        return default
    for name in names:
        value = getattr(obj, name, None)
        if value is not None:
            return value
    return default


def extract_str_list(value: Any) -> list[str]:
    """Normalize a sequence of strings or simple metadata dicts into stripped strings."""
    if value is None:
        return []
    if isinstance(value, str):
        items: Sequence[Any] = [value]
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        items = value
    else:
        return []

    cleaned: list[str] = []
    seen: set[str] = set()
    for item in items:
        if isinstance(item, str):
            text = item.strip()
        elif isinstance(item, Mapping):
            raw = get_field(item, "name", "capability", "id", "key", "value", default="")
            text = str(raw).strip() if raw is not None else ""
        else:
            continue
        if text:
            key = text.casefold()
            if key not in seen:
                seen.add(key)
                cleaned.append(text)
    return cleaned


def _normalize_phrase(text: str) -> str:
    """Lowercase and collapse punctuation/separators into single spaces."""
    lowered = text.lower().strip()
    lowered = _SEPARATOR_RE.sub(" ", lowered)
    return " ".join(lowered.split())


def _canonicalize_capability(text: str) -> tuple[str, frozenset[str]]:
    """Return canonical phrase and core meaningful token set for a capability."""
    phrase = _normalize_phrase(text)
    for source, target in _CAPABILITY_PHRASE_ALIASES:
        phrase = re.sub(rf"\b{re.escape(source)}\b", target, phrase)

    raw_tokens = phrase.split()
    canonical_tokens: list[str] = []
    for token in raw_tokens:
        mapped = _CAPABILITY_TOKEN_ALIASES.get(token, token)
        canonical_tokens.append(mapped)

    canonical_phrase = " ".join(canonical_tokens)
    core_tokens = frozenset(t for t in canonical_tokens if t not in _CAPABILITY_FILLER_TOKENS)
    return canonical_phrase, core_tokens


def _tokens_match_conservatively(req_token: str, cap_token: str) -> bool:
    """Check exact equality or very conservative prefix overlap for one token pair."""
    if req_token == cap_token:
        return True
    shorter, longer = (
        (req_token, cap_token) if len(req_token) <= len(cap_token) else (cap_token, req_token)
    )
    if len(shorter) < 5:
        return False
    return longer.startswith(shorter) and (len(shorter) / len(longer)) >= 0.75


def _capability_matches(required: str, provided: str) -> bool:
    """Determine if a server capability conservatively satisfies a required capability."""
    req_phrase, req_core = _canonicalize_capability(required)
    cap_phrase, cap_core = _canonicalize_capability(provided)
    if not req_phrase or not cap_phrase:
        return False
    if req_phrase == cap_phrase:
        return True

    if not req_core or not cap_core:
        return False

    if req_core == cap_core:
        return True

    # Conservative subset overlap: require the smaller core set to be fully covered
    # and refuse single-token matches on overly generic words (e.g. "search", "data").
    smaller, larger = (req_core, cap_core) if len(req_core) <= len(cap_core) else (cap_core, req_core)
    if len(smaller) == 1:
        only_token = next(iter(smaller))
        if only_token in _TOO_GENERIC_SINGLE_TOKENS:
            return False

    return all(any(_tokens_match_conservatively(st, lt) for lt in larger) for st in smaller)


def score_capability_relevance(
    required_caps: Sequence[str] | Any,
    server_caps: Sequence[str] | Any,
    weight: float,
) -> tuple[float, list[str], list[str]]:
    """Score exact and conservative alias/prefix capability overlap.

    Returns ``(score, matched_caps, missing_caps)`` with original required
    capability labels preserved in order.
    """
    required_list = extract_str_list(required_caps)
    server_list = extract_str_list(server_caps)

    if not required_list or weight <= 0.0:
        return 0.0, [], list(required_list)

    matched: list[str] = []
    missing: list[str] = []
    for req in required_list:
        if any(_capability_matches(req, cap) for cap in server_list):
            matched.append(req)
        else:
            missing.append(req)

    ratio = len(matched) / len(required_list)
    score = min(weight, max(0.0, weight * ratio))
    return score, matched, missing


def score_category_relevance(
    required_categories: Sequence[str] | Any,
    server_category: str | None,
    weight: float,
) -> float:
    """Score case-insensitive exact category match."""
    if not server_category or weight <= 0.0:
        return 0.0
    normalized_server = str(server_category).strip().casefold()
    if not normalized_server:
        return 0.0

    req_list = extract_str_list(required_categories)
    if not req_list:
        return 0.0

    req_normalized = {item.casefold() for item in req_list}
    return float(weight) if normalized_server in req_normalized else 0.0


def _tokenize_description_terms(value: Sequence[str] | str | Any) -> list[str]:
    """Extract ordered, deduplicated meaningful word tokens for overlap checks."""
    if value is None:
        return []
    if isinstance(value, str):
        raw_text = value
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        raw_text = " ".join(str(item) for item in value if item is not None)
    else:
        return []

    tokens: list[str] = []
    seen: set[str] = set()
    for match in _WORD_RE.finditer(raw_text.lower()):
        token = match.group(0).strip("._-+")
        if len(token) < 3 or token in _STOP_WORDS:
            continue
        if token not in seen:
            seen.add(token)
            tokens.append(token)
    return tokens


def score_description_relevance(
    prompt_terms: Sequence[str] | str | Any,
    server_name: str | None,
    server_description: str | None,
    weight: float,
) -> float:
    """Score word-boundary token overlap between prompt terms and server text.

    IMPORTANT: This score is a supplementary relevance signal only and is
    strictly capped at ``weight``. It must NEVER be treated as proof of
    technical compatibility.
    """
    if weight <= 0.0:
        return 0.0

    query_tokens = _tokenize_description_terms(prompt_terms)
    if not query_tokens:
        return 0.0

    haystack = f"{server_name or ''} {server_description or ''}".lower()
    if not haystack.strip():
        return 0.0

    matched_count = 0
    for token in query_tokens:
        pattern = rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])"
        if re.search(pattern, haystack):
            matched_count += 1

    ratio = matched_count / len(query_tokens)
    return min(weight, max(0.0, weight * ratio))


def _is_excluded_ui_technology(tech: str) -> bool:
    """Return True for generic UI/frontend frameworks excluded from MCP matching."""
    norm = _normalize_phrase(tech)
    compact = norm.replace(" ", "").replace(".", "")
    return norm in EXCLUDED_COMPATIBILITY_TECHNOLOGIES or compact in (
        EXCLUDED_COMPATIBILITY_TECHNOLOGIES
    )


def _technology_variants(tech: str) -> frozenset[str]:
    """Return conservative lowercase mention variants for a technology name."""
    norm = _normalize_phrase(tech)
    compact = norm.replace(" ", "").replace(".", "")
    variants: set[str] = set()
    if norm:
        variants.add(norm)
    if compact and compact != norm:
        variants.add(compact)
    if norm in _TECHNOLOGY_ALIASES:
        variants.update(_TECHNOLOGY_ALIASES[norm])
    if compact in _TECHNOLOGY_ALIASES:
        variants.update(_TECHNOLOGY_ALIASES[compact])
    return frozenset(v for v in variants if v)


def _extract_package_text(server_package: Any) -> str:
    """Flatten a package string or list of package metadata dicts into text."""
    if server_package is None:
        return ""
    if isinstance(server_package, str):
        return server_package
    if isinstance(server_package, Sequence) and not isinstance(server_package, (bytes, bytearray)):
        parts: list[str] = []
        for item in server_package:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, Mapping):
                pkg_id = get_field(item, "identifier", "package_name", "name", default="")
                if pkg_id:
                    parts.append(str(pkg_id))
        return " ".join(parts)
    return str(server_package)


def score_technology_compatibility(
    technologies: Sequence[str] | Any,
    server_name: str | None,
    server_description: str | None,
    server_package: Any,
    weight: float,
) -> tuple[float, list[str]]:
    """Score explicit word-boundary technology mentions on a candidate server.

    Generic UI frameworks (such as React, Vue, Tailwind) are excluded from MCP
    compatibility scoring so they cannot inflate unrelated servers.

    Returns ``(score, matched_technologies)``.
    """
    tech_list = extract_str_list(technologies)
    eligible = [tech for tech in tech_list if not _is_excluded_ui_technology(tech)]

    if not eligible or weight <= 0.0:
        return 0.0, []

    pkg_text = _extract_package_text(server_package)
    haystack = f"{server_name or ''} {server_description or ''} {pkg_text}".lower()
    if not haystack.strip():
        return 0.0, []

    matched: list[str] = []
    for tech in eligible:
        variants = _technology_variants(tech)
        if any(
            re.search(rf"(?<![a-z0-9]){re.escape(variant)}(?![a-z0-9])", haystack)
            for variant in variants
        ):
            matched.append(tech)

    ratio = len(matched) / len(eligible)
    score = min(weight, max(0.0, weight * ratio))
    return score, matched


def extract_repository_url(server_meta: Mapping[str, Any] | Any) -> str:
    """Return repository, docs, or source URL from a candidate server record."""
    direct = get_field(
        server_meta,
        "source_url",
        "repository_url",
        "docs_url",
        "documentation_url",
        "homepage_url",
        default="",
    )
    if isinstance(direct, str) and direct.strip():
        return direct.strip()

    repository = get_field(server_meta, "repository", default=None)
    if isinstance(repository, Mapping):
        url = get_field(repository, "url", "source_url", default="")
        if isinstance(url, str) and url.strip():
            return url.strip()
    elif isinstance(repository, str) and repository.strip():
        return repository.strip()

    return ""


def has_package_or_remote_info(server_meta: Mapping[str, Any] | Any) -> bool:
    """Return True if a candidate exposes package identity or remote endpoint info."""
    pkg = get_field(server_meta, "package_name", "identifier", "remote_url", default="")
    if isinstance(pkg, str) and pkg.strip():
        return True

    packages = get_field(server_meta, "packages", default=None)
    if (
        isinstance(packages, Sequence)
        and not isinstance(packages, (str, bytes, bytearray))
        and len(packages) > 0
    ):
        return True

    remotes = get_field(server_meta, "remotes", default=None)
    return (
        isinstance(remotes, Sequence)
        and not isinstance(remotes, (str, bytes, bytearray))
        and len(remotes) > 0
    )


def has_transport_info(server_meta: Mapping[str, Any] | Any) -> bool:
    """Return True if transport metadata is present directly or inside packages/remotes."""
    transport = get_field(server_meta, "transport", default="")
    if isinstance(transport, str) and transport.strip():
        return True

    for field_name in ("packages", "remotes"):
        entries = get_field(server_meta, field_name, default=None)
        if isinstance(entries, Sequence) and not isinstance(entries, (str, bytes, bytearray)):
            for entry in entries:
                if isinstance(entry, Mapping):
                    entry_transport = get_field(entry, "transport", default=None)
                    if isinstance(entry_transport, str) and entry_transport.strip():
                        return True
                    if isinstance(entry_transport, Mapping) and get_field(entry_transport, "type"):
                        return True
    return False


def score_metadata_completeness(
    server_meta: Mapping[str, Any] | Any,
    weight: float,
) -> float:
    """Score completeness and verification posture of MCP server metadata.

    Credits:
    - non-empty description (20%)
    - non-empty version (10%)
    - repository / documentation URL (20%)
    - transport info (15%)
    - package or remote endpoint info (20%)
    - non-deprecated verification status (15%)
    """
    if weight <= 0.0:
        return 0.0

    fraction = 0.0

    description = get_field(server_meta, "description", default="")
    if isinstance(description, str) and description.strip():
        fraction += 0.20

    version = get_field(server_meta, "version", default="")
    if isinstance(version, str) and version.strip():
        fraction += 0.10

    if extract_repository_url(server_meta):
        fraction += 0.20

    if has_transport_info(server_meta):
        fraction += 0.15

    if has_package_or_remote_info(server_meta):
        fraction += 0.20

    verified_status = str(get_field(server_meta, "verified_status", default="") or "").strip()
    fraction += 0.15 * _VERIFICATION_COMPLETENESS_CREDIT.get(verified_status.lower(), 0.0)

    return min(weight, max(0.0, weight * fraction))
