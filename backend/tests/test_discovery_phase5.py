"""Phase 5 test suite: MCP discovery, normalization, recommendation engine, API, and SQL."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import (
    MalformedRegistryResponseError,
    RegistryTimeoutError,
    RegistryUnavailableError,
)
from app.main import create_app
from app.models.entities import ActivityLog, MCPServer, ProjectRecommendation
from app.modules.mcp_discovery.cache import DiscoveryCache
from app.modules.mcp_discovery.normalizer import (
    deduplicate_servers,
    normalize_registry_entry,
    validate_external_url,
)
from app.modules.mcp_discovery.registry_client import MCPRegistryClient
from app.modules.recommendations.matcher import RecommendationEngine
from app.modules.recommendations.scoring import ScoringConfig
from app.services import repositories
from app.services.discovery_service import DiscoveryService, get_discovery_service

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATION_0003_PATH = (
    REPO_ROOT / "database" / "supabase" / "migrations" / "0003_mcp_discovery_recommendations.sql"
)
SCHEMA_SQL_PATH = REPO_ROOT / "database" / "supabase" / "schemas" / "schema.sql"


def _make_registry_entry(
    *,
    name: str,
    title: str = "",
    description: str = "",
    version: str = "1.0.0",
    repository_url: str = "https://github.com/example/server",
    website_url: str = "https://docs.example.com",
    package_registry: str = "npm",
    package_id: str | None = None,
    transport_type: str = "stdio",
    remotes: list[dict[str, Any]] | None = None,
    status: str = "active",
    is_latest: bool = True,
) -> dict[str, Any]:
    server: dict[str, Any] = {
        "name": name,
        "description": description,
        "version": version,
    }
    if title:
        server["title"] = title
    if repository_url:
        server["repository"] = {"url": repository_url, "source": "github"}
    if website_url:
        server["websiteUrl"] = website_url
    if package_id is not None:
        server["packages"] = [
            {
                "registryType": package_registry,
                "identifier": package_id,
                "version": version,
                "transport": {"type": transport_type},
            }
        ]
    if remotes is not None:
        server["remotes"] = remotes

    return {
        "server": server,
        "_meta": {
            "io.modelcontextprotocol.registry/official": {
                "status": status,
                "isLatest": is_latest,
                "publishedAt": "2026-01-10T00:00:00Z",
                "updatedAt": "2026-02-01T00:00:00Z",
            }
        },
    }


def _create_project_and_analysis(
    client: TestClient,
    db_session: Session,
    *,
    name: str = "Full-Stack Portal",
    analysis: dict[str, Any] | None = None,
) -> tuple[uuid.UUID, uuid.UUID]:
    resp = client.post(
        "/api/v1/projects",
        json={
            "name": name,
            "description": "Web app integrating GitHub, PostgreSQL, and Figma.",
            "project_type": "web_app",
            "natural_language_prompt": "Build a React dashboard with GitHub, PostgreSQL, and Figma.",
            "development_goal": "Accelerate PR reviews and schema visibility.",
        },
    )
    assert resp.status_code == 201
    project_id = uuid.UUID(resp.json()["id"])

    payload = analysis or {
        "project_summary": "React web dashboard integrating GitHub PRs, PostgreSQL, and Figma.",
        "project_type": "web_app",
        "complexity": "medium",
        "technologies": ["React", "GitHub", "PostgreSQL", "Figma"],
        "required_capabilities": [
            "source_code_management",
            "database",
            "design_integration",
            "team_communication",
        ],
        "integration_categories": ["Development", "Database", "Design"],
    }
    record = repositories.create_project_analysis(
        db_session,
        project_id=project_id,
        analysis_dict=payload,
        provider="mock",
        model_name="mock-v1",
    )
    return project_id, record.id


def _build_client_with_service(
    sqlite_engine: Engine,
    service: DiscoveryService,
) -> TestClient:
    from app.core.auth import get_current_user
    from tests.conftest import TEST_USER

    app = create_app()
    app.dependency_overrides[get_discovery_service] = lambda: service
    app.dependency_overrides[get_current_user] = lambda: TEST_USER
    return TestClient(app)


# ---------------------------------------------------------------------------
# 1. Registry client tests (MockTransport only — never hits live internet)
# ---------------------------------------------------------------------------


def test_registry_client_valid_response_and_cache() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(
            200,
            json={
                "servers": [
                    _make_registry_entry(
                        name="io.github.org/github-mcp",
                        title="GitHub MCP",
                        description="Manage GitHub repositories and pull requests.",
                        package_id="@example/github-mcp",
                    )
                ],
                "metadata": {},
            },
        )

    transport = httpx.MockTransport(handler)
    cache = DiscoveryCache(ttl_seconds=300)
    with httpx.Client(transport=transport) as http_client:
        reg_client = MCPRegistryClient(
            base_url="https://registry.test",
            cache=cache,
            http_client=http_client,
        )
        first = reg_client.search_servers("github")
        second = reg_client.search_servers("github")

    assert len(calls) == 1
    assert len(first) == 1
    assert first[0].registry_identifier == "io.github.org/github-mcp"
    assert first[0].package_name == "@example/github-mcp"
    assert first[0].verified_status == "community"
    assert second == first


def test_registry_client_pagination_and_loop_guard() -> None:
    requests_seen: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        cursor = request.url.params.get("cursor")
        requests_seen.append(cursor)
        if cursor is None:
            return httpx.Response(
                200,
                json={
                    "servers": [
                        _make_registry_entry(
                            name="io.example/server-a",
                            description="GitHub repo tool A",
                            package_id="@example/server-a",
                        )
                    ],
                    "metadata": {"nextCursor": "cursor-1"},
                },
            )
        if cursor == "cursor-1":
            return httpx.Response(
                200,
                json={
                    "servers": [
                        _make_registry_entry(
                            name="io.example/server-b",
                            description="GitHub repo tool B",
                            package_id="@example/server-b",
                        )
                    ],
                    # Repeat cursor to verify loop guard stops pagination.
                    "metadata": {"nextCursor": "cursor-1"},
                },
            )
        raise AssertionError("Unexpected extra pagination request")

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as http_client:
        reg_client = MCPRegistryClient(
            base_url="https://registry.test",
            max_pages=5,
            http_client=http_client,
        )
        results = reg_client.search_servers("github", use_cache=False)

    assert requests_seen == [None, "cursor-1"]
    assert {s.registry_identifier for s in results} == {
        "io.example/server-a",
        "io.example/server-b",
    }


def test_registry_client_skips_short_queries() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("HTTP request should not be issued for queries < 3 chars")

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as http_client:
        reg_client = MCPRegistryClient(
            base_url="https://registry.test",
            http_client=http_client,
        )
        assert reg_client.search_servers("") == []
        assert reg_client.search_servers("go") == []
        assert reg_client.search_servers("a b") == []


def test_registry_client_malformed_json_and_missing_servers() -> None:
    def bad_json(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"{not-valid-json")

    def missing_servers(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"metadata": {}})

    with httpx.Client(transport=httpx.MockTransport(bad_json)) as http_client:
        reg_client = MCPRegistryClient(base_url="https://registry.test", http_client=http_client)
        with pytest.raises(MalformedRegistryResponseError):
            reg_client.search_servers("github", use_cache=False)

    with httpx.Client(transport=httpx.MockTransport(missing_servers)) as http_client:
        reg_client = MCPRegistryClient(base_url="https://registry.test", http_client=http_client)
        with pytest.raises(MalformedRegistryResponseError):
            reg_client.search_servers("github", use_cache=False)


def test_registry_client_timeout_and_connect_errors() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    def connect_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with httpx.Client(transport=httpx.MockTransport(timeout_handler)) as http_client:
        reg_client = MCPRegistryClient(base_url="https://registry.test", http_client=http_client)
        with pytest.raises(RegistryTimeoutError) as exc_info:
            reg_client.search_servers("postgres", use_cache=False)
        assert exc_info.value.status_code == 504

    with httpx.Client(transport=httpx.MockTransport(connect_handler)) as http_client:
        reg_client = MCPRegistryClient(base_url="https://registry.test", http_client=http_client)
        with pytest.raises(RegistryUnavailableError) as exc_info:
            reg_client.search_servers("postgres", use_cache=False)
        assert exc_info.value.status_code == 503


def test_registry_client_deduplicates_preferring_latest_richer_entry() -> None:
    older = normalize_registry_entry(
        _make_registry_entry(
            name="io.example/postgres",
            description="Short",
            repository_url="",
            website_url="",
            is_latest=False,
        )
    )
    newer = normalize_registry_entry(
        _make_registry_entry(
            name="io.example/postgres",
            title="PostgreSQL MCP",
            description="Inspect PostgreSQL database schemas and execute read-only SQL queries.",
            package_id="@example/postgres-mcp",
            version="2.0.0",
            is_latest=True,
        )
    )
    assert older is not None and newer is not None
    deduped = deduplicate_servers([older, newer])
    assert len(deduped) == 1
    assert deduped[0].version == "2.0.0"
    assert deduped[0].package_name == "@example/postgres-mcp"


# ---------------------------------------------------------------------------
# 2. Normalizer tests
# ---------------------------------------------------------------------------


def test_normalizer_url_safety_and_runtime_transport_mapping() -> None:
    assert validate_external_url("javascript:alert(1)") == ""
    assert validate_external_url("data:text/html,<script>alert(1)</script>") == ""
    assert validate_external_url("ftp://example.com/repo") == ""
    assert validate_external_url("https://github.com/org/repo") == "https://github.com/org/repo"

    unsafe_entry = normalize_registry_entry(
        _make_registry_entry(
            name="io.example/python-sse",
            description="PostgreSQL SQL database inspector",
            repository_url="javascript:alert(1)",
            website_url="data:text/plain,evil",
            package_registry="pypi",
            package_id="example-pg-mcp",
            transport_type="sse",
        )
    )
    assert unsafe_entry is not None
    assert unsafe_entry.repository_url == ""
    assert unsafe_entry.documentation_url == ""
    assert unsafe_entry.source_url == ""
    assert unsafe_entry.runtime == "python"
    assert unsafe_entry.transport == "http-sse"
    assert unsafe_entry.category == "Database"
    assert "database" in unsafe_entry.capabilities
    assert unsafe_entry.verified_status == "community"

    docker_entry = normalize_registry_entry(
        _make_registry_entry(
            name="io.example/docker-srv",
            description="GitHub pull requests workflow monitor",
            package_registry="oci",
            package_id="ghcr.io/example/srv:1.0",
            transport_type="streamable-http",
        )
    )
    assert docker_entry is not None
    assert docker_entry.runtime == "docker"
    assert docker_entry.transport == "streamable-http"
    assert "source_code_management" in docker_entry.capabilities
    assert "ci_cd_monitoring" in docker_entry.capabilities

    remote_entry = normalize_registry_entry(
        _make_registry_entry(
            name="io.example/remote-figma",
            description="Read Figma design tokens and components.",
            repository_url="",
            website_url="",
            package_id=None,
            remotes=[{"type": "streamable-http", "url": "https://mcp.example.com/figma"}],
        )
    )
    assert remote_entry is not None
    assert remote_entry.runtime == "remote"
    assert remote_entry.transport == "streamable-http"
    assert remote_entry.verified_status == "unverified"
    assert remote_entry.verified_status != "verified"

    deprecated_entry = normalize_registry_entry(
        _make_registry_entry(
            name="io.example/old",
            description="Old tool",
            status="deprecated",
        )
    )
    assert deprecated_entry is not None
    assert deprecated_entry.verified_status == "deprecated"

    deleted_entry = normalize_registry_entry(
        _make_registry_entry(
            name="io.example/deleted",
            description="Deleted tool",
            status="deleted",
        )
    )
    assert deleted_entry is None


# ---------------------------------------------------------------------------
# 3. Recommendation engine tests
# ---------------------------------------------------------------------------


def test_recommendation_engine_matching_ranking_and_exclusions() -> None:
    analysis = {
        "project_summary": "React dashboard using GitHub, PostgreSQL, and Figma.",
        "project_type": "web_app",
        "technologies": ["React", "GitHub", "PostgreSQL", "Figma"],
        "required_capabilities": [
            "source_code_management",
            "database",
            "design_integration",
        ],
        "integration_categories": ["Development", "Database", "Design"],
    }
    candidates = [
        {
            "server_key": "github",
            "name": "GitHub MCP",
            "description": "Manage GitHub repositories, issues, and pull requests.",
            "package_name": "@modelcontextprotocol/server-github",
            "version": "1.2.0",
            "transport": "stdio",
            "repository_url": "https://github.com/modelcontextprotocol/servers",
            "category": "Development",
            "capabilities": ["source_code_management", "issue_tracking"],
            "verified_status": "verified",
        },
        {
            "server_key": "postgres",
            "name": "PostgreSQL MCP",
            "description": "Inspect PostgreSQL database schemas and run read-only queries.",
            "package_name": "@modelcontextprotocol/server-postgres",
            "version": "1.0.0",
            "transport": "stdio",
            "repository_url": "https://github.com/modelcontextprotocol/servers",
            "category": "Database",
            "capabilities": ["database"],
            "verified_status": "verified",
        },
        {
            "server_key": "figma",
            "name": "Figma MCP",
            "description": "Access Figma design files and design tokens.",
            "package_name": "@example/figma-mcp",
            "version": "",
            "transport": "",
            "repository_url": "",
            "category": "Design",
            "capabilities": ["design_integration"],
            "verified_status": "unverified",
        },
        {
            "server_key": "unrelated-weather",
            "name": "React Weather Widget MCP",
            "description": "Forecast weather for React apps.",
            "package_name": "@example/weather-mcp",
            "category": "Productivity",
            "capabilities": ["weather_forecast"],
            "verified_status": "community",
        },
        {
            "server_key": "deprecated-pg",
            "name": "Legacy PostgreSQL MCP",
            "description": "Deprecated PostgreSQL database tool.",
            "package_name": "@example/legacy-pg",
            "category": "Database",
            "capabilities": ["database"],
            "verified_status": "deprecated",
        },
    ]

    engine = RecommendationEngine(config=ScoringConfig(max_recommendations=10))
    batch = engine.recommend(analysis, candidates)

    keys = [r.server_key for r in batch.recommendations]
    assert "github" in keys
    assert "postgres" in keys
    assert "figma" in keys
    assert "unrelated-weather" not in keys
    assert "deprecated-pg" not in keys
    assert batch.excluded_count >= 2
    assert batch.uncovered_capabilities == []

    # Verify ranking order descending and transparent breakdown.
    scores = [r.score for r in batch.recommendations]
    assert scores == sorted(scores, reverse=True)
    for idx, rec in enumerate(batch.recommendations, start=1):
        assert rec.rank == idx
        assert rec.score_breakdown.total_score == rec.score
        assert "capability_relevance" in rec.score_breakdown.weights

    # Incomplete unverified server receives honest metadata warnings.
    figma_rec = next(r for r in batch.recommendations if r.server_key == "figma")
    assert any("version" in w.lower() for w in figma_rec.metadata_warnings)
    assert any("repository" in w.lower() for w in figma_rec.metadata_warnings)
    assert any("unverified" in w.lower() for w in figma_rec.metadata_warnings)

    # No-match scenario returns empty recommendations and full uncovered capabilities.
    empty_batch = engine.recommend(
        analysis,
        [candidates[3], candidates[4]],
    )
    assert empty_batch.recommendations == []
    assert empty_batch.uncovered_capabilities == [
        "source_code_management",
        "database",
        "design_integration",
    ]


# ---------------------------------------------------------------------------
# 4. API & persistence integration tests
# ---------------------------------------------------------------------------


def test_discover_and_get_recommendations_end_to_end(
    client: TestClient,
    db_session: Session,
    sqlite_engine: Engine,
) -> None:
    project_id, analysis_id = _create_project_and_analysis(client, db_session)

    def handler(request: httpx.Request) -> httpx.Response:
        q = (request.url.params.get("search") or "").lower()
        if "github" in q:
            return httpx.Response(
                200,
                json={
                    "servers": [
                        _make_registry_entry(
                            name="io.github.example/github-mcp",
                            title="GitHub MCP Server",
                            description="Manage GitHub repositories and pull requests.",
                            package_id="@example/github-mcp",
                            version="1.4.0",
                        )
                    ],
                    "metadata": {},
                },
            )
        if "postgres" in q:
            return httpx.Response(
                200,
                json={
                    "servers": [
                        _make_registry_entry(
                            name="io.github.example/postgres-mcp",
                            title="PostgreSQL MCP Server",
                            description="Inspect PostgreSQL database schemas and SQL tables.",
                            package_id="@example/postgres-mcp",
                            version="2.1.0",
                        )
                    ],
                    "metadata": {},
                },
            )
        if "figma" in q:
            return httpx.Response(
                200,
                json={
                    "servers": [
                        _make_registry_entry(
                            name="io.github.example/figma-mcp",
                            title="Figma MCP Server",
                            description="Read Figma design tokens and components.",
                            package_id="@example/figma-mcp",
                            version="0.9.0",
                        )
                    ],
                    "metadata": {},
                },
            )
        return httpx.Response(200, json={"servers": [], "metadata": {}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        reg_client = MCPRegistryClient(
            base_url="https://registry.test",
            http_client=http_client,
        )
        service = DiscoveryService(registry_client=reg_client)
        test_client = _build_client_with_service(sqlite_engine, service)
        with test_client:
            discover_resp = test_client.post(
                f"/api/v1/projects/{project_id}/discover",
                json={"include_catalog": True, "max_results": 10, "use_registry": True},
            )

            assert discover_resp.status_code == 200
            body = discover_resp.json()
            assert body["project_id"] == str(project_id)
            assert body["analysis_id"] == str(analysis_id)
            assert body["source_status"] == "live_registry"
            assert body["discovered_count"] == 3
            assert body["persisted_servers_count"] == 3
            assert len(body["recommendations"]) == 3
            assert "team_communication" in body["uncovered_capabilities"]

            # Re-run discovery to verify atomic replacement (still 3 rows, no duplicates).
            second_resp = test_client.post(
                f"/api/v1/projects/{project_id}/discover",
                json={"include_catalog": True, "max_results": 10, "use_registry": True},
            )
            assert second_resp.status_code == 200
            assert len(second_resp.json()["recommendations"]) == 3

            # Fetch via GET /recommendations with full server metadata.
            get_resp = test_client.get(f"/api/v1/projects/{project_id}/recommendations")
            assert get_resp.status_code == 200
            rec_body = get_resp.json()
            assert rec_body["project_id"] == str(project_id)
            assert rec_body["analysis_id"] == str(analysis_id)
            assert len(rec_body["recommendations"]) == 3
            assert "team_communication" in rec_body["uncovered_capabilities"]
            first_rec = rec_body["recommendations"][0]
            assert first_rec["server"]["registry_source"] == "official_mcp_registry"
            assert first_rec["server"]["version"] != ""

            # Verify both /api/v1/mcp/servers and /api/v1/mcp-servers expose extended metadata.
            list_v5 = test_client.get("/api/v1/mcp/servers")
            assert list_v5.status_code == 200
            servers_v5 = list_v5.json()
            assert len(servers_v5) == 3

            list_v3 = test_client.get("/api/v1/mcp-servers")
            assert list_v3.status_code == 200
            assert len(list_v3.json()) == 3

            srv_id = servers_v5[0]["id"]
            detail_resp = test_client.get(f"/api/v1/mcp/servers/{srv_id}")
            assert detail_resp.status_code == 200
            assert detail_resp.json()["id"] == srv_id
            assert "install_metadata" in detail_resp.json()

            missing_srv = test_client.get(f"/api/v1/mcp/servers/{uuid.uuid4()}")
            assert missing_srv.status_code == 404

    # Verify persistence using a fresh SQLAlchemy session.
    fresh_factory = sessionmaker(bind=sqlite_engine, expire_on_commit=False)
    with fresh_factory() as fresh_db:
        persisted_servers = list(fresh_db.execute(select(MCPServer)).scalars().all())
        persisted_recs = list(
            fresh_db.execute(
                select(ProjectRecommendation).where(
                    ProjectRecommendation.project_id == project_id
                )
            )
            .scalars()
            .all()
        )
        logs = list(
            fresh_db.execute(
                select(ActivityLog).where(
                    ActivityLog.project_id == project_id,
                    ActivityLog.event_type == "mcp_discovery_completed",
                )
            )
            .scalars()
            .all()
        )

    assert len(persisted_servers) == 3
    assert len(persisted_recs) == 3
    assert len(logs) == 2
    assert logs[0].metadata_["source_status"] == "live_registry"
    assert logs[0].metadata_["recommendation_count"] == 3


def test_discover_partial_registry_warning(
    client: TestClient,
    db_session: Session,
    sqlite_engine: Engine,
) -> None:
    project_id, _ = _create_project_and_analysis(client, db_session)

    def handler(request: httpx.Request) -> httpx.Response:
        q = (request.url.params.get("search") or "").lower()
        if "github" in q:
            return httpx.Response(
                200,
                json={
                    "servers": [
                        _make_registry_entry(
                            name="io.example/github",
                            title="GitHub MCP",
                            description="GitHub repository and pull request tools.",
                            package_id="@example/github",
                        )
                    ],
                    "metadata": {},
                },
            )
        return httpx.Response(503, json={"error": "unavailable"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        reg_client = MCPRegistryClient(base_url="https://registry.test", http_client=http_client)
        service = DiscoveryService(registry_client=reg_client)
        with _build_client_with_service(sqlite_engine, service) as test_client:
            resp = test_client.post(f"/api/v1/projects/{project_id}/discover")

    assert resp.status_code == 200
    body = resp.json()
    assert body["source_status"] == "registry_partial"
    assert len(body["warnings"]) >= 1
    assert len(body["recommendations"]) == 1


def test_discover_missing_analysis_returns_400(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/projects",
        json={"name": "Unanalyzed Project", "project_type": "general"},
    )
    assert resp.status_code == 201
    project_id = resp.json()["id"]

    discover_resp = client.post(f"/api/v1/projects/{project_id}/discover")
    assert discover_resp.status_code == 400
    assert "analysis" in discover_resp.json()["error"]["message"].lower()


def test_discover_and_recommendations_unknown_project_returns_404(client: TestClient) -> None:
    unknown_id = uuid.uuid4()
    assert client.post(f"/api/v1/projects/{unknown_id}/discover").status_code == 404
    assert client.get(f"/api/v1/projects/{unknown_id}/recommendations").status_code == 404


def test_registry_failure_catalog_fallback_and_strict_error(
    client: TestClient,
    db_session: Session,
    sqlite_engine: Engine,
) -> None:
    project_id, _ = _create_project_and_analysis(client, db_session)
    # Seed a curated verified catalog server.
    seeded = MCPServer(
        name="Curated GitHub MCP",
        description="Verified GitHub repository and pull request server.",
        package_name="@modelcontextprotocol/server-github",
        runtime="node",
        transport="stdio",
        source_url="https://github.com/modelcontextprotocol/servers",
        category="Development",
        capabilities=["source_code_management", "issue_tracking"],
        verified_status="verified",
        registry_source="catalog_seed",
    )
    db_session.add(seeded)
    db_session.commit()

    def connect_fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    def timeout_fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with httpx.Client(transport=httpx.MockTransport(connect_fail)) as http_client:
        service = DiscoveryService(
            registry_client=MCPRegistryClient(
                base_url="https://registry.test",
                http_client=http_client,
            )
        )
        with _build_client_with_service(sqlite_engine, service) as test_client:
            fallback_resp = test_client.post(
                f"/api/v1/projects/{project_id}/discover",
                json={"include_catalog": True, "use_registry": True},
            )
            assert fallback_resp.status_code == 200
            fb_body = fallback_resp.json()
            assert fb_body["source_status"] == "catalog_fallback"
            assert any("fell back" in w.lower() for w in fb_body["warnings"])
            assert len(fb_body["recommendations"]) == 1
            assert fb_body["recommendations"][0]["server_id"] == str(seeded.id)

            strict_resp = test_client.post(
                f"/api/v1/projects/{project_id}/discover",
                json={"include_catalog": False, "use_registry": True},
            )
            assert strict_resp.status_code == 503

    with httpx.Client(transport=httpx.MockTransport(timeout_fail)) as http_client:
        service = DiscoveryService(
            registry_client=MCPRegistryClient(
                base_url="https://registry.test",
                http_client=http_client,
            )
        )
        with _build_client_with_service(sqlite_engine, service) as test_client:
            timeout_resp = test_client.post(
                f"/api/v1/projects/{project_id}/discover",
                json={"include_catalog": False, "use_registry": True},
            )
            assert timeout_resp.status_code == 504


def test_upsert_preserves_verified_status_local_fields_and_strips_secrets(
    db_session: Session,
) -> None:
    curated = MCPServer(
        name="Curated Verified GitHub",
        description="Official curated description.",
        package_name="@modelcontextprotocol/server-github",
        runtime="node",
        transport="stdio",
        source_url="https://github.com/modelcontextprotocol/servers",
        category="Development",
        capabilities=["source_code_management"],
        verified_status="verified",
        registry_source="catalog_seed",
    )
    db_session.add(curated)
    db_session.commit()

    updated = repositories.upsert_discovered_mcp_server(
        db_session,
        {
            "registry_identifier": "io.github.modelcontextprotocol/github",
            "name": "Community Fork Name",
            "description": "",
            "package_name": "@modelcontextprotocol/server-github",
            "runtime": "node",
            "transport": "stdio",
            "repository_url": "",
            "documentation_url": "https://docs.example.com/github",
            "version": "1.5.0",
            "category": "Development",
            "capabilities": ["issue_tracking"],
            "verified_status": "community",
            "registry_source": "official_mcp_registry",
            "install_metadata": {
                "has_packages": True,
                "api_token": "should-be-stripped",
                "nested": {"password": "nope", "safe": "ok"},
            },
        },
    )

    assert updated.id == curated.id
    assert updated.verified_status == "verified"
    assert updated.name == "Curated Verified GitHub"
    assert updated.description == "Official curated description."
    assert updated.version == "1.5.0"
    assert updated.documentation_url == "https://docs.example.com/github"
    assert updated.registry_identifier == "io.github.modelcontextprotocol/github"
    assert updated.registry_source == "official_mcp_registry"
    assert updated.last_discovered_at is not None
    assert "source_code_management" in updated.capabilities
    assert "issue_tracking" in updated.capabilities
    assert "api_token" not in updated.install_metadata
    assert "password" not in updated.install_metadata["nested"]
    assert updated.install_metadata["nested"]["safe"] == "ok"


def test_project_delete_cascades_recommendations_but_keeps_mcp_servers(
    client: TestClient,
    db_session: Session,
) -> None:
    project_id, analysis_id = _create_project_and_analysis(client, db_session)
    server = MCPServer(
        name="PostgreSQL MCP",
        description="PostgreSQL inspector",
        package_name="@example/pg-cascade-test",
        runtime="node",
        transport="stdio",
        category="Database",
        capabilities=["database"],
        verified_status="community",
    )
    db_session.add(server)
    db_session.commit()

    repositories.replace_project_recommendations(
        db_session,
        project_id=project_id,
        analysis_id=analysis_id,
        items=[
            {
                "server_id": server.id,
                "rank": 1,
                "score": 88.5,
                "match_type": "partial",
                "matched_capabilities": ["database"],
                "missing_capabilities": [],
                "score_breakdown": {"total_score": 88.5},
                "explanation": "Matched database capability.",
            }
        ],
    )

    del_resp = client.delete(f"/api/v1/projects/{project_id}")
    assert del_resp.status_code == 204

    remaining_recs = list(
        db_session.execute(
            select(ProjectRecommendation).where(ProjectRecommendation.project_id == project_id)
        )
        .scalars()
        .all()
    )
    remaining_server = db_session.execute(
        select(MCPServer).where(MCPServer.id == server.id)
    ).scalar_one_or_none()
    assert remaining_recs == []
    assert remaining_server is not None


# ---------------------------------------------------------------------------
# 5. Static SQL migration & schema parity checks
# ---------------------------------------------------------------------------


def test_migration_0003_and_schema_sql_parity_and_rls() -> None:
    migration_sql = MIGRATION_0003_PATH.read_text(encoding="utf-8")
    schema_sql = SCHEMA_SQL_PATH.read_text(encoding="utf-8")

    for label, sql_text in (("0003_migration", migration_sql), ("schema.sql", schema_sql)):
        # Strip SQL line comments before checking balanced quotes/parens and policies.
        stripped_lines = [line.split("--", 1)[0] for line in sql_text.splitlines()]
        code = "\n".join(stripped_lines)

        assert code.count("(") == code.count(")"), f"Unbalanced parentheses in {label}"
        assert code.count("'") % 2 == 0, f"Unbalanced single quotes in {label}"

        assert re.search(
            r"ALTER\s+TABLE\s+public\.project_recommendations\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY\s*;",
            code,
            re.IGNORECASE,
        ), f"Missing RLS on project_recommendations in {label}"
        assert not re.search(
            r"CREATE\s+POLICY\b.*USING\s*\(\s*true\s*\)",
            code,
            re.IGNORECASE | re.DOTALL,
        ), f"Found forbidden permissive USING (true) policy in {label}"

        expected_columns = (
            "registry_identifier",
            "title",
            "version",
            "repository_url",
            "documentation_url",
            "install_metadata",
            "registry_source",
            "last_discovered_at",
        )
        for col in expected_columns:
            assert col in code, f"Missing column '{col}' in {label}"

        expected_indexes = (
            "uq_mcp_servers_registry_identifier",
            "idx_project_recommendations_project_rank",
            "idx_project_recommendations_analysis_id",
            "idx_project_recommendations_server_id",
            "idx_project_recommendations_created_at",
        )
        for idx in expected_indexes:
            assert idx in code, f"Missing index '{idx}' in {label}"

    # Verify JSON valid serialization helper was not broken in test expectations.
    assert json.loads('{"ok": true}')["ok"] is True


# ---------------------------------------------------------------------------
# 6. Regression tests: SCM capability inference & OpenAPI operation IDs
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("identifier", "title", "description", "expected_capability"),
    [
        (
            "io.github.example/postgres-mcp",
            "PostgreSQL MCP Server",
            "Inspect schemas and execute SQL queries. Hosted on GitHub.",
            "database",
        ),
        (
            "io.github.example/sqlite-mcp",
            "SQLite MCP Server",
            "Query local SQLite databases and commit transactions safely.",
            "database",
        ),
        (
            "io.github.example/figma-context-mcp",
            "Figma Context MCP",
            "Read Figma frames and design tokens. Source code on GitHub (https://github.com/example/figma-mcp).",
            "design_integration",
        ),
        (
            "io.github.example/notion-mcp",
            "Notion MCP Server",
            "Search and update Notion docs. Open source repository on GitHub.",
            "documentation",
        ),
        (
            "io.github.example/linear-mcp",
            "Linear MCP Server",
            "Manage Linear issues and tickets. Available at github.com/example/linear-mcp.",
            "issue_tracking",
        ),
        (
            "io.github.example/github-name-only",
            "",
            "",
            None,
        ),
    ],
)
def test_normalizer_avoids_scm_false_positives_for_github_hosted_servers(
    identifier: str,
    title: str,
    description: str,
    expected_capability: str | None,
) -> None:
    entry = normalize_registry_entry(
        _make_registry_entry(
            name=identifier,
            title=title,
            description=description,
            repository_url="https://github.com/example/repo",
            package_id="@example/pkg",
        )
    )
    assert entry is not None
    assert "source_code_management" not in entry.capabilities
    if expected_capability is not None:
        assert expected_capability in entry.capabilities


@pytest.mark.parametrize(
    ("identifier", "title", "description"),
    [
        ("io.github.github/github-mcp-server", "GitHub MCP Server", "Interact with GitHub."),
        ("io.example/repo-tool", "Repo Inspector", "Inspect repositories, pull requests, issues"),
        ("io.example/git-ops", "Git Helper", "Perform git repository operations and branches."),
        ("io.example/scm-helper", "Code Review Tool", "Automate source control and code reviews."),
        ("io.example/gh-actions", "CI Helper", "Manage GitHub Actions workflows and repositories."),
        ("io.example/repo-admin", "Repo Admin", "Repository management for engineering teams."),
    ],
)
def test_normalizer_preserves_genuine_scm_capability_detection(
    identifier: str,
    title: str,
    description: str,
) -> None:
    entry = normalize_registry_entry(
        _make_registry_entry(
            name=identifier,
            title=title,
            description=description,
            package_id="@example/scm",
        )
    )
    assert entry is not None
    assert "source_code_management" in entry.capabilities


def test_openapi_has_no_duplicate_operation_ids_and_both_routes_work(
    sqlite_engine: Engine,
) -> None:
    import warnings

    from app.core.auth import get_current_user
    from tests.conftest import TEST_USER

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: TEST_USER
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        schema = app.openapi()

    duplicate_warnings = [
        str(w.message) for w in caught if "duplicate operation id" in str(w.message).lower()
    ]
    assert duplicate_warnings == []
    assert "/api/v1/mcp/servers" in schema["paths"]
    assert "/api/v1/mcp-servers" not in schema["paths"]

    with TestClient(app) as test_client:
        assert test_client.get("/api/v1/mcp/servers").status_code == 200
        assert test_client.get("/api/v1/mcp-servers").status_code == 200
