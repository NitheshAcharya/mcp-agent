"""Deterministic MCP server recommendation matcher and ranking engine.

Decoupled from discovery clients, database models, and API layers: accepts
plain mappings or duck-typed objects.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.recommendations.scoring import (
    ScoreBreakdown,
    ScoringConfig,
    extract_repository_url,
    extract_str_list,
    get_field,
    has_package_or_remote_info,
    has_transport_info,
    score_capability_relevance,
    score_category_relevance,
    score_description_relevance,
    score_metadata_completeness,
    score_technology_compatibility,
)

_VERIFIED_PRIORITY: dict[str, int] = {
    "verified": 3,
    "community": 2,
    "unverified": 1,
    "deprecated": 0,
}


class ServerRecommendation(BaseModel):
    """Ranked recommendation entry with transparent scoring and honest caveats."""

    server_key: str
    rank: int = Field(ge=1)
    score: float = Field(ge=0.0, le=100.0)
    match_type: Literal["full", "partial"]
    matched_capabilities: list[str]
    missing_capabilities: list[str]
    matched_technologies: list[str]
    score_breakdown: ScoreBreakdown
    explanation: str
    metadata_warnings: list[str]


class RecommendationBatch(BaseModel):
    """Result returned by RecommendationEngine.recommend."""

    recommendations: list[ServerRecommendation]
    uncovered_capabilities: list[str]
    excluded_count: int = Field(ge=0)
    total_candidates: int = Field(ge=0)


def _resolve_server_key(candidate: Mapping[str, Any] | Any) -> str:
    """Resolve a stable identifier for matching a recommendation back to storage."""
    raw = get_field(candidate, "server_key", "package_name", "identifier", "id", "name", default="")
    return str(raw).strip() if raw is not None else ""


def _resolve_package_info(candidate: Mapping[str, Any] | Any) -> Any:
    """Extract package text or package entries for technology compatibility checks."""
    pkg_name = get_field(candidate, "package_name", "identifier", default="")
    packages = get_field(candidate, "packages", default=None)
    if (
        pkg_name
        and packages
        and isinstance(packages, Sequence)
        and not isinstance(packages, (str, bytes, bytearray))
    ):
        return [pkg_name, *packages]
    if pkg_name:
        return pkg_name
    return packages


def _collect_metadata_warnings(candidate: Mapping[str, Any] | Any) -> list[str]:
    """Build concise warnings for incomplete, unverified, or deprecated metadata."""
    warnings: list[str] = []

    description = get_field(candidate, "description", default="")
    if not (isinstance(description, str) and description.strip()):
        warnings.append("Missing description")

    version = get_field(candidate, "version", default="")
    if not (isinstance(version, str) and version.strip()):
        warnings.append("Missing version metadata")

    if not extract_repository_url(candidate):
        warnings.append("Missing repository URL")

    if not has_transport_info(candidate):
        warnings.append("Missing transport metadata")

    if not has_package_or_remote_info(candidate):
        warnings.append("Missing package or remote endpoint metadata")

    verified_status = str(get_field(candidate, "verified_status", default="") or "").strip().lower()
    if verified_status == "deprecated":
        warnings.append("Deprecated metadata")
    elif verified_status not in {"verified", "community"}:
        warnings.append("Metadata is unverified")

    return warnings


def _format_list_preview(items: Sequence[str], limit: int = 5) -> str:
    """Format a short comma-separated preview without dropping count information."""
    if len(items) <= limit:
        return ", ".join(items)
    remainder = len(items) - limit
    return f"{', '.join(items[:limit])}, and {remainder} more"


def _build_explanation(
    *,
    server_name: str,
    matched_capabilities: list[str],
    missing_capabilities: list[str],
    matched_technologies: list[str],
    category_matched: bool,
    server_category: str,
    description_score: float,
    verified_status: str,
) -> str:
    """Construct a factual, concise explanation without unverified claims."""
    label = server_name or "This server"
    reasons: list[str] = []
    if matched_capabilities:
        reasons.append(f"capability match ({_format_list_preview(matched_capabilities)})")
    if matched_technologies:
        reasons.append(f"explicit technology match ({_format_list_preview(matched_technologies)})")
    if category_matched and server_category:
        reasons.append(f"category match ({server_category})")

    if reasons:
        lead = f"{label} matched on {'; '.join(reasons)}."
    elif description_score > 0.0:
        lead = f"{label} showed supplementary description term overlap only."
    else:
        lead = f"{label} matched limited project metadata criteria."

    parts = [lead]

    if matched_capabilities:
        parts.append(f"Supported capabilities: {_format_list_preview(matched_capabilities)}.")
    else:
        parts.append("No required capabilities directly matched its listed metadata.")

    if missing_capabilities:
        parts.append(f"Missing capabilities: {_format_list_preview(missing_capabilities)}.")

    status_key = verified_status or "unverified"
    if status_key == "verified":
        parts.append("Metadata status: verified.")
    elif status_key == "community":
        parts.append("Metadata status: community (not officially verified).")
    elif status_key == "deprecated":
        parts.append("Metadata status: deprecated.")
    else:
        parts.append("Metadata status: unverified.")

    return " ".join(parts)


def _extract_prompt_terms(analysis: Mapping[str, Any] | Any) -> str:
    """Combine project summary, type, and capabilities into description overlap text."""
    parts: list[str] = []
    summary = get_field(analysis, "project_summary", default="")
    if isinstance(summary, str) and summary.strip():
        parts.append(summary.strip())

    project_type = get_field(analysis, "project_type", default="")
    if isinstance(project_type, str) and project_type.strip():
        parts.append(project_type.replace("_", " ").strip())

    for field_name in ("required_capabilities", "technologies"):
        items = extract_str_list(get_field(analysis, field_name, default=None))
        if items:
            parts.extend(items)

    return " ".join(parts)


class RecommendationEngine:
    """Evaluates, filters, ranks, and explains MCP server recommendations."""

    def __init__(self, config: ScoringConfig | None = None) -> None:
        self.config = config or ScoringConfig()

    def recommend(
        self,
        analysis: Mapping[str, Any] | Any,
        candidates: Sequence[Mapping[str, Any] | Any],
    ) -> RecommendationBatch:
        """Rank candidate MCP servers against a structured project analysis."""
        total_candidates = len(candidates)
        required_capabilities = extract_str_list(
            get_field(analysis, "required_capabilities", default=None)
        )
        technologies = extract_str_list(get_field(analysis, "technologies", default=None))
        integration_categories = extract_str_list(
            get_field(analysis, "integration_categories", default=None)
        )
        prompt_terms = _extract_prompt_terms(analysis)

        if total_candidates == 0:
            return RecommendationBatch(
                recommendations=[],
                uncovered_capabilities=required_capabilities,
                excluded_count=0,
                total_candidates=0,
            )

        weights = self.config.weights
        weight_total = weights.total()
        weight_map = weights.as_dict()

        scored_rows: list[tuple[tuple[float, int, int, str, str], ServerRecommendation]] = []
        excluded_count = 0

        for candidate in candidates:
            verified_status = (
                str(get_field(candidate, "verified_status", default="") or "").strip().lower()
            )
            if verified_status == "deprecated":
                excluded_count += 1
                continue

            server_name = str(get_field(candidate, "name", default="") or "").strip()
            server_description = str(get_field(candidate, "description", default="") or "").strip()
            server_category = str(get_field(candidate, "category", default="") or "").strip()
            server_caps = get_field(candidate, "capabilities", default=None)
            server_package = _resolve_package_info(candidate)
            server_key = _resolve_server_key(candidate)

            cap_score, matched_caps, missing_caps = score_capability_relevance(
                required_capabilities,
                server_caps,
                weights.capability_relevance,
            )
            category_score = score_category_relevance(
                integration_categories,
                server_category,
                weights.integration_category_relevance,
            )
            tech_score, matched_techs = score_technology_compatibility(
                technologies,
                server_name,
                server_description,
                server_package,
                weights.technology_compatibility,
            )

            # Hard relevance gate: unrelated servers can never pass on description
            # overlap or metadata completeness alone.
            if not matched_caps and not matched_techs and category_score == 0.0:
                excluded_count += 1
                continue

            description_score = score_description_relevance(
                prompt_terms,
                server_name,
                server_description,
                weights.description_relevance,
            )
            metadata_score = score_metadata_completeness(
                candidate,
                weights.metadata_completeness,
            )

            raw_total = (
                cap_score + category_score + description_score + tech_score + metadata_score
            )
            normalized_total = round(min(100.0, max(0.0, (raw_total / weight_total) * 100.0)), 2)

            if normalized_total < self.config.min_score_threshold:
                excluded_count += 1
                continue

            breakdown = ScoreBreakdown(
                capability_relevance=round(cap_score, 2),
                integration_category_relevance=round(category_score, 2),
                description_relevance=round(description_score, 2),
                technology_compatibility=round(tech_score, 2),
                metadata_completeness=round(metadata_score, 2),
                total_score=normalized_total,
                weights=weight_map,
            )

            match_type: Literal["full", "partial"] = (
                "full"
                if (len(required_capabilities) > 0 and len(matched_caps) > 0 and not missing_caps)
                else "partial"
            )

            warnings = _collect_metadata_warnings(candidate)
            explanation = _build_explanation(
                server_name=server_name or server_key,
                matched_capabilities=matched_caps,
                missing_capabilities=missing_caps,
                matched_technologies=matched_techs,
                category_matched=category_score > 0.0,
                server_category=server_category,
                description_score=description_score,
                verified_status=verified_status,
            )

            recommendation = ServerRecommendation(
                server_key=server_key,
                rank=1,
                score=normalized_total,
                match_type=match_type,
                matched_capabilities=matched_caps,
                missing_capabilities=missing_caps,
                matched_technologies=matched_techs,
                score_breakdown=breakdown,
                explanation=explanation,
                metadata_warnings=warnings,
            )

            verified_priority = _VERIFIED_PRIORITY.get(verified_status, 0)
            sort_key = (
                -normalized_total,
                -verified_priority,
                -len(matched_caps),
                server_name.lower(),
                server_key.lower(),
            )
            scored_rows.append((sort_key, recommendation))

        scored_rows.sort(key=lambda item: item[0])
        selected = [rec for _, rec in scored_rows[: self.config.max_recommendations]]

        ranked: list[ServerRecommendation] = [
            rec.model_copy(update={"rank": index}) for index, rec in enumerate(selected, start=1)
        ]

        covered_keys: set[str] = {
            cap.casefold() for rec in ranked for cap in rec.matched_capabilities
        }
        uncovered_capabilities = [
            cap for cap in required_capabilities if cap.casefold() not in covered_keys
        ]

        return RecommendationBatch(
            recommendations=ranked,
            uncovered_capabilities=uncovered_capabilities,
            excluded_count=excluded_count,
            total_candidates=total_candidates,
        )
