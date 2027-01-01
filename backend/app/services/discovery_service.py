"""Service orchestrating MCP registry discovery, catalog persistence, and ranking."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import (
    BadRequestError,
    MalformedRegistryResponseError,
    RegistryTimeoutError,
    RegistryUnavailableError,
)
from app.models.entities import MCPServer
from app.modules.mcp_discovery.registry_client import MCPRegistryClient
from app.modules.recommendations.matcher import RecommendationEngine
from app.modules.recommendations.scoring import ScoringConfig
from app.schemas.discovery import (
    DiscoverProjectRequest,
    DiscoveryResultResponse,
    DiscoverySourceStatus,
    ProjectRecommendationsResponse,
    RecommendationItemRead,
)
from app.services import repositories


def _extract_required_capabilities(analysis_payload: Mapping[str, Any] | None) -> list[str]:
    if not isinstance(analysis_payload, Mapping):
        return []
    raw = analysis_payload.get("required_capabilities")
    if not isinstance(raw, list):
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if not text:
            continue
        key = text.casefold()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


def _extract_analysis_summary(analysis_payload: Mapping[str, Any] | None) -> str | None:
    if not isinstance(analysis_payload, Mapping):
        return None
    raw = analysis_payload.get("project_summary")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def _server_to_candidate(server: MCPServer) -> dict[str, Any]:
    install_meta = server.install_metadata if isinstance(server.install_metadata, dict) else {}
    return {
        "server_key": str(server.id),
        "id": str(server.id),
        "registry_identifier": server.registry_identifier,
        "name": server.name,
        "title": server.title,
        "description": server.description,
        "package_name": server.package_name,
        "runtime": server.runtime,
        "transport": server.transport,
        "source_url": server.source_url,
        "repository_url": server.repository_url,
        "documentation_url": server.documentation_url,
        "version": server.version,
        "category": server.category,
        "capabilities": list(server.capabilities or []),
        "verified_status": server.verified_status,
        "packages": install_meta.get("packages") or [],
        "remotes": install_meta.get("remotes") or [],
    }


def _resolve_server(
    server_key: str,
    *,
    by_id: dict[str, MCPServer],
    by_registry_id: dict[str, MCPServer],
    by_package_name: dict[str, MCPServer],
) -> MCPServer | None:
    key = server_key.strip()
    if not key:
        return None
    return (
        by_id.get(key)
        or by_registry_id.get(key)
        or by_package_name.get(key)
    )


class DiscoveryService:
    """Coordinates live registry discovery, server upsert, recommendation ranking, and persistence."""

    def __init__(
        self,
        *,
        registry_client: MCPRegistryClient | None = None,
        recommendation_engine: RecommendationEngine | None = None,
    ) -> None:
        self._registry_client = registry_client
        self._recommendation_engine = recommendation_engine

    def _run_registry_discovery(
        self,
        analysis_dict: Mapping[str, Any],
    ) -> tuple[list[Any], list[str], list[str]]:
        if self._registry_client is not None:
            return self._registry_client.discover_for_analysis(analysis_dict)
        with MCPRegistryClient() as client:
            return client.discover_for_analysis(analysis_dict)

    def _build_engine(self, max_results: int) -> RecommendationEngine:
        if self._recommendation_engine is None:
            return RecommendationEngine(config=ScoringConfig(max_recommendations=max_results))
        base_config = self._recommendation_engine.config
        return RecommendationEngine(
            config=ScoringConfig(
                weights=base_config.weights,
                min_score_threshold=base_config.min_score_threshold,
                max_recommendations=max_results,
            )
        )

    def discover_and_recommend(
        self,
        db: Session,
        project_id: uuid.UUID | str,
        request: DiscoverProjectRequest,
    ) -> DiscoveryResultResponse:
        """Discover MCP servers for the project's latest analysis and persist recommendations."""
        project = repositories.get_project(db, project_id)
        analyses = repositories.list_project_analyses(db, project.id, limit=1)
        if not analyses:
            raise BadRequestError(
                "Run AI requirement analysis before discovering MCP servers."
            )

        latest_analysis = analyses[0]
        analysis_dict = latest_analysis.analysis if isinstance(latest_analysis.analysis, dict) else {}
        analysis_summary = _extract_analysis_summary(analysis_dict) or ""
        required_capabilities = _extract_required_capabilities(analysis_dict)

        warnings: list[str] = []
        registry_queries: list[str] = []
        discovered_servers: list[Any] = []
        source_status: DiscoverySourceStatus = "catalog_fallback"

        if request.use_registry:
            try:
                discovered_servers, registry_queries, registry_warnings = (
                    self._run_registry_discovery(analysis_dict)
                )
            except (
                RegistryUnavailableError,
                RegistryTimeoutError,
                MalformedRegistryResponseError,
            ) as exc:
                if not request.include_catalog:
                    raise
                source_status = "catalog_fallback"
                warnings.append(
                    f"Live MCP registry discovery failed ({exc.code}); fell back to local catalog."
                )
            else:
                if registry_warnings:
                    source_status = "registry_partial"
                    warnings.extend(registry_warnings)
                else:
                    source_status = "live_registry"
        elif not request.include_catalog:
            warnings.append("Both registry discovery and catalog inclusion are disabled.")

        persisted_servers: list[MCPServer] = []
        for entry in discovered_servers:
            metadata: Mapping[str, Any] = (
                entry if isinstance(entry, Mapping) else entry.model_dump()
            )
            server = repositories.upsert_discovered_mcp_server(db, metadata)
            persisted_servers.append(server)

        candidate_map: dict[uuid.UUID, MCPServer] = {srv.id: srv for srv in persisted_servers}
        if request.include_catalog:
            for catalog_server in repositories.list_mcp_servers(db, limit=200):
                candidate_map.setdefault(catalog_server.id, catalog_server)

        candidate_servers = list(candidate_map.values())
        by_id: dict[str, MCPServer] = {}
        by_registry_id: dict[str, MCPServer] = {}
        by_package_name: dict[str, MCPServer] = {}
        for srv in candidate_servers:
            by_id[str(srv.id)] = srv
            if srv.registry_identifier:
                by_registry_id[srv.registry_identifier] = srv
            if srv.package_name:
                by_package_name[srv.package_name] = srv

        engine = self._build_engine(request.max_results)
        candidate_payloads = [_server_to_candidate(srv) for srv in candidate_servers]
        batch = engine.recommend(analysis_dict, candidate_payloads)

        items_to_persist: list[dict[str, Any]] = []
        for rec in batch.recommendations:
            matched_server = _resolve_server(
                rec.server_key,
                by_id=by_id,
                by_registry_id=by_registry_id,
                by_package_name=by_package_name,
            )
            if matched_server is None:
                warnings.append(
                    f"Skipped recommendation '{rec.server_key}' because no persisted server matched."
                )
                continue
            items_to_persist.append(
                {
                    "server_id": matched_server.id,
                    "rank": len(items_to_persist) + 1,
                    "score": rec.score,
                    "match_type": rec.match_type,
                    "matched_capabilities": list(rec.matched_capabilities),
                    "missing_capabilities": list(rec.missing_capabilities),
                    "score_breakdown": rec.score_breakdown.model_dump(),
                    "explanation": rec.explanation,
                }
            )

        persisted_recs = repositories.replace_project_recommendations(
            db,
            project_id=project.id,
            analysis_id=latest_analysis.id,
            items=items_to_persist,
            activity_metadata={
                "source_status": source_status,
                "registry_queries": registry_queries,
                "discovered_count": len(discovered_servers),
                "persisted_servers_count": len(persisted_servers),
                "evaluated_candidates_count": len(candidate_servers),
                "excluded_count": batch.excluded_count,
                "warnings_count": len(warnings),
            },
        )

        covered = {
            cap.casefold()
            for rec in persisted_recs
            for cap in (rec.matched_capabilities or [])
            if isinstance(cap, str)
        }
        uncovered_capabilities = [
            cap for cap in required_capabilities if cap.casefold() not in covered
        ]

        generated_at = (
            max(rec.created_at for rec in persisted_recs)
            if persisted_recs
            else datetime.now(UTC)
        )

        return DiscoveryResultResponse(
            project_id=project.id,
            analysis_id=latest_analysis.id,
            analysis_summary=analysis_summary,
            source_status=source_status,
            registry_queries=registry_queries,
            discovered_count=len(discovered_servers),
            persisted_servers_count=len(persisted_servers),
            evaluated_candidates_count=len(candidate_servers),
            excluded_count=batch.excluded_count,
            uncovered_capabilities=uncovered_capabilities,
            warnings=warnings,
            generated_at=generated_at,
            recommendations=[RecommendationItemRead.model_validate(rec) for rec in persisted_recs],
        )

    def get_project_recommendations(
        self,
        db: Session,
        project_id: uuid.UUID | str,
    ) -> ProjectRecommendationsResponse:
        """Return persisted recommendations and capability coverage for a project."""
        project = repositories.get_project(db, project_id)
        analyses = repositories.list_project_analyses(db, project.id, limit=1)
        latest_analysis = analyses[0] if analyses else None
        analysis_dict = (
            latest_analysis.analysis
            if latest_analysis is not None and isinstance(latest_analysis.analysis, dict)
            else None
        )

        required_capabilities = _extract_required_capabilities(analysis_dict)
        analysis_summary = _extract_analysis_summary(analysis_dict)
        recommendations = repositories.list_project_recommendations(db, project.id)

        covered = {
            cap.casefold()
            for rec in recommendations
            for cap in (rec.matched_capabilities or [])
            if isinstance(cap, str)
        }
        uncovered_capabilities = [
            cap for cap in required_capabilities if cap.casefold() not in covered
        ]

        generated_at = (
            max(rec.created_at for rec in recommendations) if recommendations else None
        )
        analysis_id = (
            recommendations[0].analysis_id
            if recommendations and recommendations[0].analysis_id is not None
            else (latest_analysis.id if latest_analysis is not None else None)
        )

        return ProjectRecommendationsResponse(
            project_id=project.id,
            analysis_id=analysis_id,
            analysis_summary=analysis_summary,
            required_capabilities=required_capabilities,
            uncovered_capabilities=uncovered_capabilities,
            generated_at=generated_at,
            recommendations=[RecommendationItemRead.model_validate(rec) for rec in recommendations],
        )


def get_discovery_service() -> DiscoveryService:
    """FastAPI dependency returning a default DiscoveryService instance."""
    return DiscoveryService()
