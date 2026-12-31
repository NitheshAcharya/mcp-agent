"""HTTP client for discovering MCP servers from the Official MCP Registry v0.1."""

import re
from collections.abc import Mapping
from typing import Any, Self

import httpx

from app.core.config import settings
from app.core.errors import (
    AppError,
    MalformedRegistryResponseError,
    RegistryTimeoutError,
    RegistryUnavailableError,
)
from app.modules.mcp_discovery.cache import DiscoveryCache
from app.modules.mcp_discovery.normalizer import deduplicate_servers, normalize_registry_entry
from app.modules.mcp_discovery.schemas import DiscoveredServer

_MAX_DISCOVERY_QUERIES = 5
_MIN_QUERY_CHARS = 3
_MAX_QUERY_LENGTH = 80
_QUERY_CLEAN_RE = re.compile(r"[^\w.\-+/ ]+")

_CAPABILITY_QUERY_MAP: dict[str, list[str]] = {
    "source_code_management": ["github"],
    "database": ["postgres", "database"],
    "design_integration": ["figma", "design"],
    "issue_tracking": ["issue", "linear"],
    "documentation": ["notion", "docs"],
    "team_communication": ["slack"],
    "file_access": ["filesystem"],
    "ci_cd_monitoring": ["github actions"],
    "web_search": ["search"],
    "browser_automation": ["playwright"],
    "deployment": ["docker"],
}

_CATEGORY_QUERY_MAP: dict[str, list[str]] = {
    "database": ["database"],
    "design": ["design"],
    "productivity": ["notion"],
    "development": ["github"],
}


def _sanitize_query(raw: Any) -> str:
    if not isinstance(raw, str):
        return ""
    cleaned = _QUERY_CLEAN_RE.sub(" ", raw).replace("_", " ")
    cleaned = " ".join(cleaned.split()).strip().lower()
    if len(cleaned) > _MAX_QUERY_LENGTH:
        cleaned = cleaned[:_MAX_QUERY_LENGTH].strip()
    non_ws_len = len("".join(cleaned.split()))
    if non_ws_len < _MIN_QUERY_CHARS:
        return ""
    return cleaned


def build_search_queries(analysis: Mapping[str, Any]) -> list[str]:
    """Build up to 5 deduplicated registry search queries (>= 3 chars each).

    Prioritizes explicit ``technologies`` first, then ``required_capabilities``,
    then ``integration_categories``.
    """
    candidates: list[str] = []

    technologies = analysis.get("technologies")
    if isinstance(technologies, list):
        for tech in technologies:
            term = _sanitize_query(tech)
            if term:
                candidates.append(term)

    capabilities = analysis.get("required_capabilities")
    if isinstance(capabilities, list):
        for cap in capabilities:
            if not isinstance(cap, str):
                continue
            key = cap.strip().lower().replace(" ", "_").replace("-", "_")
            mapped = _CAPABILITY_QUERY_MAP.get(key)
            if mapped:
                for term in mapped:
                    sanitized = _sanitize_query(term)
                    if sanitized:
                        candidates.append(sanitized)
            else:
                sanitized = _sanitize_query(cap)
                if sanitized:
                    candidates.append(sanitized)

    categories = analysis.get("integration_categories")
    if isinstance(categories, list):
        for cat in categories:
            if not isinstance(cat, str):
                continue
            key = cat.strip().lower()
            mapped = _CATEGORY_QUERY_MAP.get(key)
            if mapped:
                for term in mapped:
                    sanitized = _sanitize_query(term)
                    if sanitized:
                        candidates.append(sanitized)
            else:
                sanitized = _sanitize_query(cat)
                if sanitized:
                    candidates.append(sanitized)

    deduped: list[str] = []
    seen: set[str] = set()
    for term in candidates:
        if term in seen:
            continue
        seen.add(term)
        deduped.append(term)
        if len(deduped) >= _MAX_DISCOVERY_QUERIES:
            break
    return deduped


class MCPRegistryClient:
    """Read-only client for querying the Official MCP Registry v0.1 API."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        timeout: float | None = None,
        max_pages: int | None = None,
        page_limit: int | None = None,
        cache: DiscoveryCache | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        raw_base = base_url if base_url is not None else settings.mcp_registry_base_url
        self.base_url = raw_base.rstrip("/")
        self.timeout = (
            float(timeout) if timeout is not None else settings.mcp_registry_timeout_seconds
        )
        self.max_pages = max(
            1,
            int(max_pages) if max_pages is not None else settings.mcp_registry_max_pages,
        )
        self.page_limit = min(
            100,
            max(
                1,
                int(page_limit) if page_limit is not None else settings.mcp_registry_page_limit,
            ),
        )
        self.cache = (
            cache
            if cache is not None
            else DiscoveryCache(ttl_seconds=settings.mcp_registry_cache_ttl_seconds)
        )
        self._owns_client = http_client is None
        self._http_client = http_client or httpx.Client(
            timeout=self.timeout,
            headers={"Accept": "application/json"},
        )

    def close(self) -> None:
        """Close the internally created HTTP client, if owned by this instance."""
        if self._owns_client:
            self._http_client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def build_search_queries(self, analysis: Mapping[str, Any]) -> list[str]:
        """Instance wrapper around module-level ``build_search_queries``."""
        return build_search_queries(analysis)

    def search_servers(
        self,
        query: str,
        *,
        limit: int | None = None,
        max_pages: int | None = None,
        use_cache: bool = True,
    ) -> list[DiscoveredServer]:
        """Search the Official MCP Registry for ``query`` with cursor pagination and caching.

        Queries shorter than 3 non-whitespace characters return ``[]`` without issuing
        an HTTP request (the official registry rejects shorter search strings).
        """
        cleaned_query = query.strip()
        if len("".join(cleaned_query.split())) < _MIN_QUERY_CHARS:
            return []

        effective_limit = self.page_limit if limit is None else min(100, max(1, int(limit)))
        effective_max_pages = (
            self.max_pages if max_pages is None else max(1, int(max_pages))
        )
        cache_key = (
            f"{self.base_url}|q={cleaned_query.lower()}"
            f"|limit={effective_limit}|pages={effective_max_pages}"
        )

        if use_cache:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached

        discovered: list[DiscoveredServer] = []
        cursor: str | None = None
        seen_cursors: set[str] = set()
        endpoint = f"{self.base_url}/v0.1/servers"

        for _ in range(effective_max_pages):
            params: dict[str, Any] = {
                "search": cleaned_query,
                "limit": effective_limit,
            }
            if cursor:
                params["cursor"] = cursor

            payload = self._fetch_page(endpoint, params)
            raw_servers = payload.get("servers")
            if not isinstance(raw_servers, list):
                raise MalformedRegistryResponseError(
                    "MCP registry response is missing a 'servers' list."
                )

            for entry in raw_servers:
                normalized = normalize_registry_entry(entry)
                if normalized is not None:
                    discovered.append(normalized)

            metadata = payload.get("metadata")
            next_cursor = metadata.get("nextCursor") if isinstance(metadata, dict) else None
            if not isinstance(next_cursor, str) or not next_cursor.strip():
                break
            next_cursor = next_cursor.strip()
            if next_cursor == cursor or next_cursor in seen_cursors:
                break
            seen_cursors.add(next_cursor)
            cursor = next_cursor

        deduped = deduplicate_servers(discovered)
        if use_cache:
            self.cache.set(cache_key, deduped)
        return deduped

    def discover_for_analysis(
        self,
        analysis: Mapping[str, Any],
    ) -> tuple[list[DiscoveredServer], list[str], list[str]]:
        """Run registry discovery for a prompt analysis mapping.

        Returns ``(deduplicated_servers, queries_executed, warnings)``. Individual query
        failures are tolerated and recorded as sanitized warnings; if all executed queries
        fail, the last registry error is raised.
        """
        queries = self.build_search_queries(analysis)
        if not queries:
            return [], [], []

        all_servers: list[DiscoveredServer] = []
        queries_executed: list[str] = []
        warnings: list[str] = []
        succeeded = 0
        last_error: AppError | None = None

        for query in queries:
            queries_executed.append(query)
            try:
                results = self.search_servers(query)
            except (
                RegistryTimeoutError,
                RegistryUnavailableError,
                MalformedRegistryResponseError,
            ) as exc:
                last_error = exc
                warnings.append(f"Registry query '{query}' failed ({exc.code}).")
                continue
            succeeded += 1
            all_servers.extend(results)

        if succeeded == 0 and last_error is not None:
            raise last_error

        return deduplicate_servers(all_servers), queries_executed, warnings

    def _fetch_page(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self._http_client.get(endpoint, params=params, timeout=self.timeout)
        except httpx.TimeoutException as exc:
            raise RegistryTimeoutError("MCP registry request timed out.") from exc
        except httpx.RequestError as exc:
            raise RegistryUnavailableError("Could not connect to the MCP registry.") from exc

        if response.status_code != 200:
            if response.status_code in {404, 408, 429} or response.status_code >= 500:
                raise RegistryUnavailableError(
                    f"MCP registry returned HTTP {response.status_code}.",
                    details={"status_code": response.status_code},
                )
            raise MalformedRegistryResponseError(
                f"MCP registry rejected request with HTTP {response.status_code}.",
                details={"status_code": response.status_code},
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise MalformedRegistryResponseError(
                "MCP registry returned invalid JSON."
            ) from exc

        if not isinstance(payload, dict):
            raise MalformedRegistryResponseError(
                "MCP registry response body must be a JSON object."
            )
        return payload
