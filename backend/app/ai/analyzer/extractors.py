"""Deterministic normalization, grounding, and gap-detection helpers."""

from __future__ import annotations

import re
from typing import Any, get_args

from app.ai.schemas.analysis import IntegrationCategory

ALLOWED_CATEGORIES: tuple[IntegrationCategory, ...] = get_args(IntegrationCategory)
_ALLOWED_CATEGORY_SET: frozenset[str] = frozenset(ALLOWED_CATEGORIES)

_CONTROL_OR_NEWLINE_RE = re.compile(r"[\x00-\x1f\x7f]+")
_MULTISPACE_RE = re.compile(r"\s+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

# Canonical lowercase technology keys mapped to accepted surface forms in user prompts.
_TECH_ALIASES: dict[str, tuple[str, ...]] = {
    "postgresql": ("postgresql", "postgres", "psql", "pg"),
    "postgres": ("postgresql", "postgres", "psql", "pg"),
    "mysql": ("mysql",),
    "mariadb": ("mariadb",),
    "sqlite": ("sqlite", "sqlite3"),
    "mongodb": ("mongodb", "mongo"),
    "redis": ("redis",),
    "supabase": ("supabase",),
    "firebase": ("firebase",),
    "dynamodb": ("dynamodb", "dynamo db"),
    "firestore": ("firestore",),
    "prisma": ("prisma",),
    "sqlalchemy": ("sqlalchemy",),
    "typescript": ("typescript", "ts"),
    "javascript": ("javascript", "js"),
    "python": ("python", "py"),
    "golang": ("golang", "go"),
    "go": ("golang", "go"),
    "rust": ("rust",),
    "java": ("java",),
    "kotlin": ("kotlin",),
    "swift": ("swift",),
    "csharp": ("c#", "csharp", "c-sharp"),
    "c#": ("c#", "csharp", "c-sharp"),
    "cpp": ("c++", "cpp"),
    "c++": ("c++", "cpp"),
    "dotnet": (".net", "dotnet", "asp.net"),
    ".net": (".net", "dotnet", "asp.net"),
    "ruby": ("ruby",),
    "rails": ("rails", "ruby on rails"),
    "php": ("php",),
    "laravel": ("laravel",),
    "react": ("react", "react.js", "reactjs"),
    "reactjs": ("react", "react.js", "reactjs"),
    "react native": ("react native", "react-native"),
    "nextjs": ("next.js", "nextjs", "next js"),
    "next.js": ("next.js", "nextjs", "next js"),
    "vue": ("vue", "vue.js", "vuejs"),
    "vuejs": ("vue", "vue.js", "vuejs"),
    "nuxt": ("nuxt", "nuxt.js", "nuxtjs"),
    "angular": ("angular",),
    "svelte": ("svelte", "sveltekit"),
    "nodejs": ("node.js", "nodejs", "node js", "node"),
    "node.js": ("node.js", "nodejs", "node js", "node"),
    "node": ("node.js", "nodejs", "node js", "node"),
    "express": ("express", "express.js", "expressjs"),
    "nestjs": ("nestjs", "nest.js", "nest js"),
    "fastapi": ("fastapi", "fast api"),
    "django": ("django",),
    "flask": ("flask",),
    "tailwind": ("tailwind", "tailwind css", "tailwindcss"),
    "tailwindcss": ("tailwind", "tailwind css", "tailwindcss"),
    "tailwind css": ("tailwind", "tailwind css", "tailwindcss"),
    "graphql": ("graphql", "graph ql"),
    "rest": ("rest", "restful"),
    "docker": ("docker",),
    "kubernetes": ("kubernetes", "k8s"),
    "terraform": ("terraform",),
    "aws": ("aws", "amazon web services"),
    "gcp": ("gcp", "google cloud", "google cloud platform"),
    "azure": ("azure", "microsoft azure"),
    "vercel": ("vercel",),
    "netlify": ("netlify",),
    "github": ("github",),
    "gitlab": ("gitlab",),
    "bitbucket": ("bitbucket",),
    "figma": ("figma",),
    "slack": ("slack",),
    "discord": ("discord",),
    "linear": ("linear",),
    "jira": ("jira",),
    "notion": ("notion",),
    "confluence": ("confluence",),
    "stripe": ("stripe",),
    "openai": ("openai",),
    "ollama": ("ollama",),
    "elasticsearch": ("elasticsearch", "elastic search"),
    "kafka": ("kafka",),
    "rabbitmq": ("rabbitmq",),
    "celery": ("celery",),
    "playwright": ("playwright",),
    "pytest": ("pytest",),
    "vite": ("vite",),
    "flutter": ("flutter",),
    "expo": ("expo",),
    "r": ("r language", "r programming", "r"),
}

# Short aliases that are common English words or abbreviations requiring case-sensitive matching.
_CASE_SENSITIVE_ALIASES: frozenset[str] = frozenset({"go", "r"})

_CAPABILITY_ALIASES: dict[str, str] = {
    "source_control": "source_code_management",
    "source_code": "source_code_management",
    "code_repository": "source_code_management",
    "code_repositories": "source_code_management",
    "repo_management": "source_code_management",
    "repository_management": "source_code_management",
    "git": "source_code_management",
    "git_integration": "source_code_management",
    "github": "source_code_management",
    "github_integration": "source_code_management",
    "gitlab": "source_code_management",
    "gitlab_integration": "source_code_management",
    "vcs": "source_code_management",
    "version_control": "source_code_management",
    "db": "database",
    "db_access": "database",
    "db_integration": "database",
    "db_connectivity": "database",
    "database_access": "database",
    "database_connectivity": "database",
    "database_integration": "database",
    "database_management": "database",
    "sql": "database",
    "sql_access": "database",
    "postgres": "database",
    "postgresql": "database",
    "design": "design_integration",
    "ui_design": "design_integration",
    "design_tool": "design_integration",
    "design_tools": "design_integration",
    "design_access": "design_integration",
    "figma": "design_integration",
    "figma_integration": "design_integration",
    "issues": "issue_tracking",
    "issue_tracker": "issue_tracking",
    "bug_tracking": "issue_tracking",
    "ticket_tracking": "issue_tracking",
    "project_tracking": "issue_tracking",
    "jira": "issue_tracking",
    "linear": "issue_tracking",
    "docs": "documentation",
    "doc_access": "documentation",
    "documentation_access": "documentation",
    "knowledge_base": "documentation",
    "wiki": "documentation",
    "notion": "documentation",
    "confluence": "documentation",
    "chat": "team_communication",
    "messaging": "team_communication",
    "communication": "team_communication",
    "notifications": "team_communication",
    "slack": "team_communication",
    "slack_integration": "team_communication",
    "discord": "team_communication",
    "teams": "team_communication",
    "files": "file_access",
    "file_system": "file_access",
    "filesystem": "file_access",
    "local_files": "file_access",
    "file_management": "file_access",
    "file_storage": "file_access",
    "ci_cd": "ci_cd_monitoring",
    "cicd": "ci_cd_monitoring",
    "ci": "ci_cd_monitoring",
    "cd": "ci_cd_monitoring",
    "pipelines": "ci_cd_monitoring",
    "github_actions": "ci_cd_monitoring",
    "build_monitoring": "ci_cd_monitoring",
    "deploy": "cloud_deployment",
    "deployment": "cloud_deployment",
    "hosting": "cloud_deployment",
    "cloud": "cloud_deployment",
    "cloud_hosting": "cloud_deployment",
    "infrastructure": "cloud_deployment",
    "monitoring": "monitoring_and_logging",
    "logging": "monitoring_and_logging",
    "observability": "monitoring_and_logging",
    "error_tracking": "monitoring_and_logging",
    "telemetry": "monitoring_and_logging",
    "analytics": "analytics_reporting",
    "metrics": "analytics_reporting",
    "reporting": "analytics_reporting",
    "bi": "analytics_reporting",
}

_CATEGORY_ALIASES: dict[str, IntegrationCategory] = {
    "dev": "development",
    "coding": "development",
    "code": "development",
    "source_control": "development",
    "source_code_management": "development",
    "git": "development",
    "vcs": "development",
    "engineering": "development",
    "software_development": "development",
    "db": "database",
    "data": "database",
    "sql": "database",
    "storage": "database",
    "persistence": "database",
    "ui": "design",
    "ux": "design",
    "figma": "design",
    "graphics": "design",
    "docs": "productivity",
    "documentation": "productivity",
    "project_management": "productivity",
    "task_management": "productivity",
    "tasks": "productivity",
    "issues": "productivity",
    "issue_tracking": "productivity",
    "planning": "productivity",
    "wiki": "productivity",
    "chat": "communication",
    "messaging": "communication",
    "email": "communication",
    "notifications": "communication",
    "collab": "communication",
    "collaboration": "communication",
    "team_communication": "communication",
    "infra": "infrastructure",
    "devops": "infrastructure",
    "cloud": "infrastructure",
    "deployment": "infrastructure",
    "hosting": "infrastructure",
    "ci_cd": "infrastructure",
    "cicd": "infrastructure",
    "ops": "infrastructure",
    "monitoring": "infrastructure",
    "observability": "infrastructure",
    "metrics": "analytics",
    "reporting": "analytics",
    "bi": "analytics",
    "telemetry": "analytics",
    "other": "general",
    "misc": "general",
    "miscellaneous": "general",
}

_CAPABILITY_TO_CATEGORY: dict[str, IntegrationCategory] = {
    "source_code_management": "development",
    "file_access": "development",
    "database": "database",
    "design_integration": "design",
    "issue_tracking": "productivity",
    "documentation": "productivity",
    "team_communication": "communication",
    "ci_cd_monitoring": "infrastructure",
    "cloud_deployment": "infrastructure",
    "monitoring_and_logging": "infrastructure",
    "analytics_reporting": "analytics",
}

_DB_MENTION_TERMS = ("database", "db", "sql", "relational", "nosql", "datastore")
_DB_ENGINE_TERMS = (
    "postgresql",
    "postgres",
    "psql",
    "sqlite",
    "sqlite3",
    "mysql",
    "mariadb",
    "supabase",
    "mongodb",
    "mongo",
    "redis",
    "dynamodb",
    "firestore",
    "cockroachdb",
    "oracle",
    "mssql",
    "sql server",
    "planetscale",
    "neon",
    "turso",
)

_BACKEND_MENTION_TERMS = ("backend", "api", "rest api", "graphql api", "server", "microservice")
_BACKEND_TECH_TERMS = (
    "python",
    "fastapi",
    "django",
    "flask",
    "node",
    "node.js",
    "nodejs",
    "express",
    "nestjs",
    "golang",
    "rust",
    "java",
    "spring",
    "c#",
    ".net",
    "ruby",
    "rails",
    "php",
    "laravel",
    "supabase",
    "firebase",
)

_AUTH_MENTION_TERMS = ("auth", "authentication", "login", "oauth", "sso", "jwt", "sign-in", "signin")
_AUTH_PROVIDER_TERMS = (
    "clerk",
    "auth0",
    "supabase",
    "firebase",
    "cognito",
    "okta",
    "nextauth",
    "keycloak",
    "passport",
    "oauth2",
    "jwt",
    "session",
    "better auth",
)

_DEPLOY_MENTION_TERMS = ("deploy", "deployment", "hosting", "cloud", "production")
_DEPLOY_PLATFORM_TERMS = (
    "aws",
    "gcp",
    "google cloud",
    "azure",
    "vercel",
    "netlify",
    "render",
    "fly.io",
    "railway",
    "heroku",
    "docker",
    "kubernetes",
    "k8s",
    "cloudflare",
    "digitalocean",
    "supabase",
)


def _to_snake_case(value: str) -> str:
    return _NON_ALNUM_RE.sub("_", value.strip().lower()).strip("_")


def _clean_single_line(value: str, max_len: int) -> str:
    cleaned = _CONTROL_OR_NEWLINE_RE.sub(" ", value)
    cleaned = _MULTISPACE_RE.sub(" ", cleaned).strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip()
    return cleaned


def _term_in_text(term: str, text_original: str, text_lower: str) -> bool:
    escaped = re.escape(term)
    pattern = rf"(?<![a-z0-9_+#]){escaped}(?![a-z0-9_+#])"
    if term in _CASE_SENSITIVE_ALIASES:
        return re.search(pattern, text_original) is not None
    return re.search(pattern, text_lower, flags=re.IGNORECASE) is not None


def _any_term_in_text(terms: tuple[str, ...], text_original: str, text_lower: str) -> bool:
    return any(_term_in_text(term, text_original, text_lower) for term in terms)


def sanitize_string_list(
    items: Any,
    *,
    max_items: int = 15,
    max_len: int = 240,
) -> list[str]:
    """Sanitize an untrusted list of strings into bounded, trimmed, unique entries."""
    if not isinstance(items, (list, tuple)):
        return []

    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, str):
            continue
        cleaned = _clean_single_line(item, max_len=max_len)
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
        if len(result) >= max_items:
            break
    return result


def normalize_technologies(
    raw_techs: Any,
    source_prompt: str,
    *,
    max_items: int = 20,
) -> list[str]:
    """Deduplicate, trim, and retain only technologies grounded in the user prompt."""
    candidates = sanitize_string_list(raw_techs, max_items=max_items * 2, max_len=80)
    prompt_lower = source_prompt.lower()

    grounded: list[str] = []
    seen: set[str] = set()
    for tech in candidates:
        key = tech.lower()
        if key in seen:
            continue
        if _is_tech_grounded(tech, source_prompt, prompt_lower):
            seen.add(key)
            grounded.append(tech)
            if len(grounded) >= max_items:
                break
    return grounded


def _is_tech_grounded(tech: str, prompt_original: str, prompt_lower: str) -> bool:
    tech_lower = tech.lower().strip()
    if tech_lower in _TECH_ALIASES:
        for alias in _TECH_ALIASES[tech_lower]:
            if alias in _CASE_SENSITIVE_ALIASES:
                pattern = rf"(?<![A-Za-z0-9_]){re.escape(alias.capitalize())}(?![A-Za-z0-9_])"
                if re.search(pattern, prompt_original) is not None:
                    return True
            elif _term_in_text(alias, prompt_original, prompt_lower):
                return True
        return False

    # Check exact candidate name directly against prompt.
    if _term_in_text(tech_lower, prompt_original, prompt_lower):
        return True

    # Handle dotted/spaced variants (e.g. "Next.js" vs "NextJS", "TailwindCSS" vs "Tailwind CSS").
    compact = _NON_ALNUM_RE.sub("", tech_lower)
    if len(compact) >= 3:
        compact_prompt = _NON_ALNUM_RE.sub("", prompt_lower)
        if compact in compact_prompt:
            # Verify at least one word-sized token appears to avoid spurious cross-word matches.
            tokens = [tok for tok in _NON_ALNUM_RE.split(tech_lower) if len(tok) >= 3]
            if tokens and all(tok in prompt_lower for tok in tokens):
                return True
    return False


def normalize_capabilities(raw_caps: Any, *, max_items: int = 15) -> list[str]:
    """Normalize capability identifiers to deduplicated canonical snake_case."""
    candidates = sanitize_string_list(raw_caps, max_items=max_items * 2, max_len=80)
    normalized: list[str] = []
    seen: set[str] = set()
    for cap in candidates:
        snake = _to_snake_case(cap)
        if not snake:
            continue
        canonical = _CAPABILITY_ALIASES.get(snake, snake)
        if canonical in seen:
            continue
        seen.add(canonical)
        normalized.append(canonical)
        if len(normalized) >= max_items:
            break
    return normalized


def normalize_categories(
    raw_categories: Any,
    capabilities: list[str],
) -> list[IntegrationCategory]:
    """Map aliases into allowed IntegrationCategory values and derive from capabilities."""
    candidates = sanitize_string_list(raw_categories, max_items=20, max_len=60)
    result: list[IntegrationCategory] = []
    seen: set[str] = set()

    for item in candidates:
        snake = _to_snake_case(item)
        if not snake:
            continue
        mapped: IntegrationCategory | None = None
        if snake in _ALLOWED_CATEGORY_SET:
            mapped = snake  # type: ignore[assignment]
        elif snake in _CATEGORY_ALIASES:
            mapped = _CATEGORY_ALIASES[snake]
        if mapped is not None and mapped not in seen:
            seen.add(mapped)
            result.append(mapped)

    for cap in capabilities:
        derived = _CAPABILITY_TO_CATEGORY.get(cap)
        if derived is not None and derived not in seen:
            seen.add(derived)
            result.append(derived)

    return result


def detect_missing_information(
    prompt_text: str,
    technologies: list[str],
    capabilities: list[str],
    existing_missing: list[str],
    *,
    max_items: int = 15,
) -> list[str]:
    """Preserve model gap notes and append conservative deterministic hints when missing."""
    result = sanitize_string_list(existing_missing, max_items=max_items, max_len=240)
    existing_blob = " ".join(result).lower()
    prompt_lower = prompt_text.lower()
    tech_blob = " ".join(technologies).lower()
    combined_original = f"{prompt_text} {' '.join(technologies)}"
    combined_lower = f"{prompt_lower} {tech_blob}"

    def _add_if_absent(hint: str, cover_keywords: tuple[str, ...]) -> None:
        if len(result) >= max_items:
            return
        if any(kw in existing_blob for kw in cover_keywords):
            return
        result.append(hint)

    if len(prompt_text.split()) < 6:
        _add_if_absent(
            "More detail about the project goals, core features, and target users is needed.",
            ("goal", "feature", "detail", "scope", "more information", "target user"),
        )

    mentions_db = "database" in capabilities or _any_term_in_text(
        _DB_MENTION_TERMS, prompt_text, prompt_lower
    )
    has_db_engine = _any_term_in_text(_DB_ENGINE_TERMS, combined_original, combined_lower)
    if mentions_db and not has_db_engine:
        _add_if_absent(
            "Specific database engine or provider is not specified.",
            ("database", "db engine", "postgres", "sql", "storage"),
        )

    mentions_backend = _any_term_in_text(_BACKEND_MENTION_TERMS, prompt_text, prompt_lower)
    has_backend_tech = _any_term_in_text(_BACKEND_TECH_TERMS, combined_original, combined_lower)
    if mentions_backend and not has_backend_tech:
        _add_if_absent(
            "Preferred backend language or framework is not specified.",
            ("backend", "framework", "language", "api stack"),
        )

    mentions_auth = _any_term_in_text(_AUTH_MENTION_TERMS, prompt_text, prompt_lower)
    has_auth_provider = _any_term_in_text(_AUTH_PROVIDER_TERMS, combined_original, combined_lower)
    if mentions_auth and not has_auth_provider:
        _add_if_absent(
            "Authentication provider or strategy is not specified.",
            ("auth", "login", "identity", "oauth", "sso"),
        )

    mentions_deploy = _any_term_in_text(_DEPLOY_MENTION_TERMS, prompt_text, prompt_lower)
    has_deploy_platform = _any_term_in_text(
        _DEPLOY_PLATFORM_TERMS, combined_original, combined_lower
    )
    if mentions_deploy and not has_deploy_platform:
        _add_if_absent(
            "Target deployment or hosting platform is not specified.",
            ("deploy", "hosting", "cloud", "platform", "infrastructure"),
        )

    return result
