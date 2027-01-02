"""Beginner-friendly Guided Setup & Intelligent Automation service."""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.schemas.analysis import ProjectAnalysisRead, ProjectAnalyzeRequest
from app.ai.services.analysis_service import AnalysisService
from app.core.errors import AppError, BadRequestError
from app.models.entities import Installation, SetupPlan
from app.schemas.discovery import DiscoverProjectRequest
from app.schemas.execution import CreateExecutionJobRequest
from app.schemas.guided_setup import (
    GuidedEnvironmentReadiness,
    GuidedInstallRequest,
    GuidedInstallResponse,
    GuidedPermissionSummary,
    GuidedPrepareRequest,
    GuidedPrepareResponse,
    GuidedPrerequisiteItem,
    GuidedRecommendationItem,
    GuidedRecoveryHint,
    GuidedRequirementField,
    GuidedStartRequest,
    GuidedStartResponse,
    GuidedStatusResponse,
)
from app.schemas.jobs import ExecutionJobRead
from app.schemas.mcp_health import (
    McpCredentialUpdateRequest,
    McpHealthTriggerRequest,
    McpToolsDiscoverRequest,
)
from app.schemas.projects import ProjectCreate, ProjectRead
from app.schemas.setup_plans import (
    GenerateSetupPlansRequest,
    PlanDecisionRequest,
    SetupPlanRead,
    UpdateSetupPlanRequest,
)
from app.services import execution_service, repositories
from app.services.agent_hub import agent_hub
from app.services.discovery_service import DiscoveryService
from app.services.mcp_runtime_service import McpRuntimeService, get_mcp_runtime_service
from app.services.setup_plan_service import SetupPlanService

logger = logging.getLogger(__name__)

_CAPABILITY_LABELS: dict[str, str] = {
    "source_code_management": "Source code & repositories",
    "repository_management": "Repository & pull request management",
    "issue_tracking": "Issue & task tracking",
    "database": "Database access",
    "database_access": "Database queries & schema inspection",
    "sql_querying": "SQL querying",
    "design_integration": "Design files & tokens",
    "filesystem_access": "Local files & folders",
    "web_search": "Web search",
    "browser_automation": "Browser automation",
    "communication": "Team messaging & notifications",
    "documentation": "Docs & knowledge base",
    "productivity": "Productivity & notes",
}

_KNOWN_ENV_HINTS: dict[str, dict[str, str]] = {
    "GITHUB_PERSONAL_ACCESS_TOKEN": {
        "label": "GitHub Access Token",
        "description": "Lets the assistant read your repositories, issues, and pull requests.",
        "help_text": "Create a token at GitHub → Settings → Developer settings → Personal access tokens.",
        "placeholder": "ghp_... or github_pat_...",
    },
    "GITHUB_TOKEN": {
        "label": "GitHub Access Token",
        "description": "Lets the assistant read your repositories, issues, and pull requests.",
        "help_text": "Create a token at GitHub → Settings → Developer settings → Personal access tokens.",
        "placeholder": "ghp_... or github_pat_...",
    },
    "POSTGRES_CONNECTION_STRING": {
        "label": "PostgreSQL Connection URL",
        "description": "Connection string for the PostgreSQL database you want to query.",
        "help_text": "Usually looks like postgresql://user:password@host:5432/database.",
        "placeholder": "postgresql://...",
    },
    "DATABASE_URL": {
        "label": "Database Connection URL",
        "description": "Connection string for your database.",
        "help_text": "Copy this from your database dashboard (Supabase, Neon, or local Postgres).",
        "placeholder": "postgresql://...",
    },
    "FIGMA_ACCESS_TOKEN": {
        "label": "Figma Personal Access Token",
        "description": "Lets the assistant read Figma design files and tokens.",
        "help_text": "Generate a token in Figma → Account Settings → Personal access tokens.",
        "placeholder": "figd_...",
    },
    "NOTION_API_KEY": {
        "label": "Notion Integration Secret",
        "description": "Lets the assistant search and update Notion pages you share with it.",
        "help_text": "Create an internal integration at notion.so/my-integrations.",
        "placeholder": "secret_... or ntn_...",
    },
    "SLACK_BOT_TOKEN": {
        "label": "Slack Bot Token",
        "description": "Lets the assistant read channels and post messages you approve.",
        "help_text": "Find this under OAuth & Permissions in your Slack App settings.",
        "placeholder": "xoxb-...",
    },
    "BRAVE_API_KEY": {
        "label": "Brave Search API Key",
        "description": "Allows the assistant to search the web using Brave Search.",
        "help_text": "Get a free API key at brave.com/search/api.",
        "placeholder": "BSA...",
    },
}


def derive_project_title(goal: str) -> str:
    """Create a clean, readable project name from a natural-language goal."""
    normalized = re.sub(r"\s+", " ", goal).strip()
    if not normalized:
        return "New AI Workspace"
    first_clause = re.split(r"[\r\n.!?]", normalized)[0].strip() or normalized
    if len(first_clause) <= 48:
        return first_clause
    sliced = first_clause[:45]
    last_space = sliced.lastIndexOf(" ") if hasattr(sliced, "lastIndexOf") else sliced.rfind(" ")
    clean_cut = sliced[:last_space] if last_space > 20 else sliced
    return f"{clean_cut.rstrip()}..."


def _humanize_token(token: str) -> str:
    cleaned = token.strip()
    if cleaned.lower() in _CAPABILITY_LABELS:
        return _CAPABILITY_LABELS[cleaned.lower()]
    return cleaned.replace("_", " ").replace("-", " ").strip().capitalize()


def _select_best_ai_provider(
    analysis_service: AnalysisService,
    requested_provider: str | None = None,
    requested_model: str | None = None,
) -> tuple[str | None, str | None, str]:
    """Automatically pick a ready AI provider and model when not explicitly specified."""
    status = analysis_service.list_providers_status()
    providers = status.providers

    if requested_provider:
        matching = next((p for p in providers if p.provider == requested_provider), None)
        if matching and matching.status == "ready":
            return matching.provider, requested_model or matching.default_model, matching.message

    default_item = next((p for p in providers if p.provider == status.default_provider), None)
    if default_item and default_item.status == "ready":
        return default_item.provider, requested_model or default_item.default_model, default_item.message

    first_ready = next((p for p in providers if p.status == "ready"), None)
    if first_ready is not None:
        return first_ready.provider, requested_model or first_ready.default_model, first_ready.message

    return None, None, (
        "No AI provider is ready yet. Connect Ollama locally or add an OpenAI-compatible API key in Settings."
    )


def get_environment_readiness(
    db: Session,
    *,
    analysis_service: AnalysisService | None = None,
) -> GuidedEnvironmentReadiness:
    """Return a beginner-friendly readiness summary across AI, Local Agent, and runtimes."""
    ai_svc = analysis_service or AnalysisService()
    ai_provider, ai_model, ai_message = _select_best_ai_provider(ai_svc)
    ai_ready = ai_provider is not None

    agents = execution_service.get_agents_status(db, hub=agent_hub)
    online_agent = next((a for a in agents.agents if a.connected), None)

    caps = dict(online_agent.capabilities or {}) if online_agent else {}
    runtimes_raw = caps.get("runtimes") if isinstance(caps.get("runtimes"), Mapping) else {}
    runtimes = {str(k): bool(v) for k, v in runtimes_raw.items()}
    keyring_available = bool(caps.get("keyring_available", False))
    default_client = str(caps.get("default_target_client") or "claude_desktop")

    recovery_hints: list[GuidedRecoveryHint] = []
    if not ai_ready:
        recovery_hints.append(
            GuidedRecoveryHint(
                title="AI provider not configured",
                description=(
                    "Set OPENAI_API_KEY in backend/.env or start Ollama locally so the assistant can understand your goal."
                ),
                action_type="configure_ai",
            )
        )
    if online_agent is None:
        recovery_hints.append(
            GuidedRecoveryHint(
                title="Local Companion Agent is offline",
                description=(
                    "The Local Companion runs on your computer to safely install integrations and store your keys locally."
                ),
                action_type="start_local_agent",
                command_hint="cd local-agent && python -m local_agent.main",
            )
        )

    return GuidedEnvironmentReadiness(
        ai_ready=ai_ready,
        ai_provider=ai_provider,
        ai_model=ai_model,
        ai_message=ai_message,
        local_agent_connected=online_agent is not None,
        local_agent_id=online_agent.id if online_agent else None,
        local_agent_name=(online_agent.name or online_agent.id) if online_agent else None,
        default_target_client=default_client,
        available_runtimes=runtimes,
        keyring_available=keyring_available,
        recovery_hints=recovery_hints,
    )


def _build_recovery_hints_from_error(error_text: str) -> list[GuidedRecoveryHint]:
    lowered = error_text.lower()
    hints: list[GuidedRecoveryHint] = []

    if "offline" in lowered or "no local" in lowered or "not connected" in lowered or "agent" in lowered:
        hints.append(
            GuidedRecoveryHint(
                title="Start your Local Companion Agent",
                description="Make sure the Local Companion is running on your computer so it can finish setup.",
                action_type="start_local_agent",
                command_hint="cd local-agent && python -m local_agent.main",
            )
        )
    if "npm" in lowered or "npx" in lowered or "node" in lowered:
        hints.append(
            GuidedRecoveryHint(
                title="Install Node.js (includes npm & npx)",
                description="This integration runs on Node.js. Install the LTS version from nodejs.org and restart the Local Companion.",
                action_type="install_runtime",
            )
        )
    if "python" in lowered or "pip" in lowered or "uv" in lowered:
        hints.append(
            GuidedRecoveryHint(
                title="Check Python / uv installation",
                description="This integration requires Python. Ensure Python 3.11+ is on your PATH.",
                action_type="install_runtime",
            )
        )
    if "docker" in lowered:
        hints.append(
            GuidedRecoveryHint(
                title="Start Docker Desktop",
                description="This integration runs inside a container. Make sure Docker Desktop is installed and running.",
                action_type="install_runtime",
            )
        )
    if any(tok in lowered for tok in ("credential", "token", "api_key", "unauthorized", "401", "auth", "secret", "missing")):
        hints.append(
            GuidedRecoveryHint(
                title="Check your API key or token",
                description="The service rejected the credentials or a required key is missing. Re-enter a valid token and try again.",
                action_type="enter_credentials",
            )
        )
    if "timeout" in lowered or "network" in lowered or "connection" in lowered:
        hints.append(
            GuidedRecoveryHint(
                title="Network or connection timeout",
                description="Check your internet connection and retry the step.",
                action_type="check_network",
            )
        )
    if not hints:
        hints.append(
            GuidedRecoveryHint(
                title="Retry setup",
                description="You can safely retry installation or review your configuration values.",
                action_type="retry",
            )
        )
    return hints


def _translate_permission(perm: Any) -> GuidedPermissionSummary:
    if isinstance(perm, Mapping):
        name = str(perm.get("name") or perm.get("permission") or "")
        desc = str(perm.get("description") or "").strip()
        risk = str(perm.get("risk_level") or "low").lower()
    else:
        name = str(getattr(perm, "name", "") or "")
        desc = str(getattr(perm, "description", "") or "").strip()
        risk = str(getattr(perm, "risk_level", "low") or "low").lower()

    if risk not in {"low", "medium", "high"}:
        risk = "low"

    plain = desc or _humanize_token(name) or "Access requested by this integration."
    return GuidedPermissionSummary(
        plain_summary=plain,
        risk_level=risk,  # type: ignore[arg-type]
        technical_name=name,
    )


def _build_env_field(name: str, *, required: bool, already_configured: bool) -> GuidedRequirementField:
    hint = _KNOWN_ENV_HINTS.get(name.upper())
    label = hint["label"] if hint else _humanize_token(name)
    description = (
        hint["description"]
        if hint
        else f"Credential needed by this integration ({name}). Stored securely in your computer's credential vault."
    )
    help_text = hint["help_text"] if hint else "Stored locally on your computer — never saved in the cloud database."
    placeholder = hint["placeholder"] if hint else f"Enter {label}"
    return GuidedRequirementField(
        key=name,
        label=label,
        description=description,
        field_type="secret",
        required=required,
        is_secret=True,
        already_configured=already_configured,
        default_value=None,
        help_text=help_text,
        placeholder=placeholder,
    )


class GuidedSetupService:
    """Orchestrates the 5-step beginner-friendly setup & automation workflow."""

    def __init__(
        self,
        *,
        analysis_service: AnalysisService | None = None,
        discovery_service: DiscoveryService | None = None,
        setup_plan_service: SetupPlanService | None = None,
        runtime_service: McpRuntimeService | None = None,
    ) -> None:
        self._analysis_service = analysis_service or AnalysisService()
        self._discovery_service = discovery_service or DiscoveryService()
        self._setup_plan_service = setup_plan_service or SetupPlanService()
        self._runtime_service = runtime_service

    def _get_runtime_service(self) -> McpRuntimeService:
        return self._runtime_service or get_mcp_runtime_service()

    def start_guided_flow(
        self,
        db: Session,
        request: GuidedStartRequest,
    ) -> GuidedStartResponse:
        """Step 1 -> 2: Understand goal, create/update project, analyze, and discover MCPs."""
        env = get_environment_readiness(db, analysis_service=self._analysis_service)
        selected_provider = request.provider or env.ai_provider
        selected_model = request.model or env.ai_model

        if not selected_provider:
            raise AppError(
                "No AI provider is ready yet. Please configure Ollama or an OpenAI-compatible API key in Settings first.",
                code="ai_provider_unavailable",
                status_code=503,
                details={"recovery_hints": [h.model_dump() for h in env.recovery_hints]},
            )

        if request.project_id is not None:
            project = repositories.get_project(db, request.project_id)
            if request.goal and request.goal != project.development_goal:
                from app.schemas.projects import ProjectUpdate

                project = repositories.update_project(
                    db,
                    project.id,
                    ProjectUpdate(
                        natural_language_prompt=request.goal,
                        development_goal=request.goal,
                    ),
                )
        else:
            project = repositories.create_project(
                db,
                ProjectCreate(
                    name=derive_project_title(request.goal),
                    description="Created via Guided AI Setup.",
                    project_type="general",
                    status="active",
                    natural_language_prompt=request.goal,
                    development_goal=request.goal,
                ),
            )

        analysis_orm = self._analysis_service.analyze_and_persist(
            db,
            project.id,
            ProjectAnalyzeRequest(
                prompt=request.goal,
                provider=selected_provider,  # type: ignore[arg-type]
                model=selected_model,
            ),
        )
        analysis_record = ProjectAnalysisRead.model_validate(analysis_orm)

        discovery_result = self._discovery_service.discover_and_recommend(
            db,
            project.id,
            DiscoverProjectRequest(include_catalog=True, max_results=8, use_registry=False),
        )
        if len(discovery_result.recommendations) < 3:
            discovery_result = self._discovery_service.discover_and_recommend(
                db,
                project.id,
                DiscoverProjectRequest(include_catalog=True, max_results=8, use_registry=True),
            )

        installations = {
            str(inst.server_id): inst
            for inst in db.scalars(select(Installation)).all()
        }

        recommendations: list[GuidedRecommendationItem] = []
        for idx, rec in enumerate(discovery_result.recommendations):
            srv = rec.server
            inst = installations.get(str(rec.server_id))
            score_int = round(float(rec.score))
            match_level: str = "strong" if score_int >= 70 else ("good" if score_int >= 45 else "partial")
            install_meta = srv.install_metadata if isinstance(srv.install_metadata, Mapping) else {}
            method = str(
                install_meta.get("recommended_method")
                or srv.runtime
                or srv.transport
                or "automatic"
            )
            recommendations.append(
                GuidedRecommendationItem(
                    server_id=rec.server_id,
                    name=srv.name,
                    title=srv.title or srv.name,
                    description=srv.description or "MCP integration for your workspace.",
                    category=(srv.category or "general").capitalize(),
                    verified=str(srv.verified_status).lower() == "verified",
                    score=score_int,
                    match_level=match_level,  # type: ignore[arg-type]
                    why_recommended=rec.explanation,
                    matched_capabilities=[_humanize_token(c) for c in rec.matched_capabilities],
                    missing_capabilities=[_humanize_token(c) for c in rec.missing_capabilities],
                    installation_method=method,
                    is_recommended_pick=(idx == 0),
                    already_installed=bool(inst and inst.installation_status == "installed"),
                    already_connected=bool(inst and inst.connection_status == "connected"),
                )
            )

        caps = [
            _humanize_token(c)
            for c in analysis_record.analysis.required_capabilities
        ]
        plain_summary = (
            analysis_record.analysis.project_summary
            or "Your assistant understood your goal and searched for matching integrations."
        )

        return GuidedStartResponse(
            project=ProjectRead.model_validate(project),
            plain_english_understanding=plain_summary,
            detected_capabilities=caps,
            analysis=analysis_record,
            recommendations=recommendations,
            environment=env,
            warnings=discovery_result.warnings,
        )

    async def prepare_integration(
        self,
        db: Session,
        request: GuidedPrepareRequest,
    ) -> GuidedPrepareResponse:
        """Step 2 -> 3/4: Generate setup plan with smart defaults, check prerequisites & credentials."""
        env = get_environment_readiness(db, analysis_service=self._analysis_service)
        server = repositories.get_mcp_server(db, request.server_id)
        plans = self._setup_plan_service.generate_plans(
            db,
            request.project_id,
            GenerateSetupPlansRequest(server_ids=[request.server_id]),
        )
        plan = plans[0]

        method = plan.installation_method
        runtimes = env.available_runtimes
        prerequisites: list[GuidedPrerequisiteItem] = []

        prerequisites.append(
            GuidedPrerequisiteItem(
                name="Local Companion Agent",
                satisfied=env.local_agent_connected,
                required=True,
                detail=(
                    f"Connected ({env.local_agent_name})"
                    if env.local_agent_connected
                    else "Not currently connected to this dashboard."
                ),
                recovery_hint=(
                    None
                    if env.local_agent_connected
                    else "Start the Local Companion Agent on your computer to install and run integrations."
                ),
            )
        )

        if method == "npm":
            has_node = bool(runtimes.get("node") and (runtimes.get("npm") or runtimes.get("npx")))
            prerequisites.append(
                GuidedPrerequisiteItem(
                    name="Node.js & npm",
                    satisfied=has_node if env.local_agent_connected else False,
                    required=True,
                    detail=(
                        "Node.js and npm are available on your computer."
                        if has_node
                        else "Node.js / npm was not detected (or Local Companion is offline)."
                    ),
                    recovery_hint=None if has_node else "Install Node.js LTS from nodejs.org.",
                )
            )
        elif method == "pypi":
            has_py = bool(runtimes.get("python") or runtimes.get("uv"))
            prerequisites.append(
                GuidedPrerequisiteItem(
                    name="Python / uv",
                    satisfied=has_py if env.local_agent_connected else False,
                    required=True,
                    detail=(
                        "Python environment is ready on your computer."
                        if has_py
                        else "Python / uv was not detected."
                    ),
                    recovery_hint=None if has_py else "Install Python 3.11+ or uv.",
                )
            )
        elif method == "docker":
            has_docker = bool(runtimes.get("docker"))
            prerequisites.append(
                GuidedPrerequisiteItem(
                    name="Docker",
                    satisfied=has_docker if env.local_agent_connected else False,
                    required=True,
                    detail=(
                        "Docker is available on your computer."
                        if has_docker
                        else "Docker was not detected."
                    ),
                    recovery_hint=None if has_docker else "Install and start Docker Desktop.",
                )
            )

        # Check already-stored credentials via Phase 8 runtime service
        present_env_names: set[str] = set()
        if env.local_agent_connected:
            try:
                cred_status = await self._get_runtime_service().get_credentials_status(
                    db,
                    request.server_id,
                    project_id=request.project_id,
                )
                present_env_names = {
                    req.name for req in cred_status.requirements if req.present
                }
            except (AppError, RuntimeError, ValueError, OSError) as exc:  # pragma: no cover - defensive fallback
                logger.debug("Could not fetch credential status during prepare: %s", exc)

        required_inputs: list[GuidedRequirementField] = []
        already_satisfied_count = 0

        for field in plan.plan_data.configuration_fields:
            if field.is_secret:
                already_set = field.key in present_env_names
                if already_set:
                    already_satisfied_count += 1
                required_inputs.append(
                    _build_env_field(field.key, required=field.required, already_configured=already_set)
                )
            else:
                existing_val = (plan.user_config or {}).get(field.key, field.default_value)
                has_val = existing_val not in (None, "", [])
                if has_val:
                    already_satisfied_count += 1
                required_inputs.append(
                    GuidedRequirementField(
                        key=field.key,
                        label=field.label or _humanize_token(field.key),
                        description=field.description or "Configuration setting for this integration.",
                        field_type=field.field_type if field.field_type in {"string", "path_list", "url", "boolean", "number"} else "string",  # type: ignore[arg-type]
                        required=field.required,
                        is_secret=False,
                        already_configured=has_val,
                        default_value=existing_val,
                        help_text=(
                            "Specify the folders you want the assistant to access (comma-separated)."
                            if field.field_type == "path_list"
                            else ""
                        ),
                        placeholder=(
                            "C:\\Users\\You\\Projects"
                            if field.field_type == "path_list"
                            else f"Enter {field.label or field.key}"
                        ),
                    )
                )

        existing_keys = {item.key for item in required_inputs}
        for env_req in plan.plan_data.required_env_vars:
            if env_req.name in existing_keys:
                continue
            already_set = env_req.name in present_env_names
            if already_set:
                already_satisfied_count += 1
            required_inputs.append(
                _build_env_field(
                    env_req.name,
                    required=env_req.required,
                    already_configured=already_set,
                )
            )

        permissions = [_translate_permission(p) for p in plan.plan_data.required_permissions]
        if not permissions:
            permissions = [
                GuidedPermissionSummary(
                    plain_summary="Connects only when you approve actions in the AI Assistant.",
                    risk_level="low",
                    technical_name="explicit_approval",
                )
            ]

        prereqs_ok = all(item.satisfied for item in prerequisites if item.required)
        recovery_hints: list[GuidedRecoveryHint] = []
        if not env.local_agent_connected:
            recovery_hints.extend(env.recovery_hints)

        security_summary = (
            "Your keys stay in your computer's secure credential vault and are never saved in the cloud database. "
            "Every tool action still requires your approval when it modifies data."
        )

        return GuidedPrepareResponse(
            project_id=request.project_id,
            server_id=request.server_id,
            server_name=server.name,
            server_title=server.title or server.name,
            category=(server.category or "general").capitalize(),
            verified=str(server.verified_status).lower() == "verified",
            plan=plan,
            installation_method=method,
            target_client=env.default_target_client,
            prerequisites_ok=prereqs_ok,
            prerequisites=prerequisites,
            required_inputs=required_inputs,
            already_satisfied_count=already_satisfied_count,
            permissions=permissions,
            security_summary=security_summary,
            ready_for_approval=prereqs_ok,
            recovery_hints=recovery_hints,
        )

    async def approve_and_install(
        self,
        db: Session,
        request: GuidedInstallRequest,
    ) -> GuidedInstallResponse:
        """Step 5: Persist non-secret config, store secrets in OS keyring, approve, and execute."""
        if not request.approved:
            raise BadRequestError("Explicit user approval is required before installing an integration.")

        plan = repositories.get_setup_plan(db, request.plan_id)
        if plan.project_id != request.project_id:
            raise BadRequestError("Setup plan does not belong to the specified project.")

        updated_plan: SetupPlanRead
        if request.non_secret_config:
            updated_plan = self._setup_plan_service.update_plan(
                db,
                plan.id,
                UpdateSetupPlanRequest(
                    user_config=request.non_secret_config,
                    notes="Configured via Guided Setup.",
                ),
            )
        else:
            updated_plan = SetupPlanRead.model_validate(plan)

        credentials_saved: list[str] = []
        runtime_svc = self._get_runtime_service()
        for env_name, env_value in request.credentials.items():
            clean_name = str(env_name).strip()
            clean_val = str(env_value).strip()
            if not clean_name or not clean_val:
                continue
            await runtime_svc.update_credential(
                db,
                plan.server_id,
                McpCredentialUpdateRequest(env_var_name=clean_name, value=clean_val),
                project_id=request.project_id,
            )
            credentials_saved.append(clean_name)

        if updated_plan.status == "needs_information":
            missing_non_secret = [
                f.key
                for f in updated_plan.plan_data.configuration_fields
                if f.required
                and not f.is_secret
                and not (updated_plan.user_config or {}).get(f.key)
                and f.default_value in (None, "", [])
            ]
            if missing_non_secret:
                raise BadRequestError(
                    f"Please fill in required settings before approving: {', '.join(missing_non_secret)}"
                )
            plan.status = "under_review"
            db.commit()
            db.refresh(plan)
            updated_plan = SetupPlanRead.model_validate(plan)

        if updated_plan.status != "approved":
            updated_plan = self._setup_plan_service.approve_plan(
                db,
                plan.id,
                PlanDecisionRequest(notes="Approved via Guided Setup."),
            )

        env = get_environment_readiness(db, analysis_service=self._analysis_service)
        target_client = (request.target_client or env.default_target_client or "claude_desktop").strip()

        job_orm = await execution_service.create_and_dispatch_job(
            db,
            request.project_id,
            CreateExecutionJobRequest(
                setup_plan_id=plan.id,
                agent_id=env.local_agent_id,
                target_client=target_client,
                overwrite_approved=True,
            ),
            hub=agent_hub,
        )
        job = ExecutionJobRead.model_validate(job_orm)

        return GuidedInstallResponse(
            job=job,
            plan=updated_plan,
            credentials_saved=credentials_saved,
            stage="installing",
            message="Approved! Installing and configuring your integration on your computer...",
        )

    async def get_install_status(
        self,
        db: Session,
        job_id: uuid.UUID,
        *,
        finalize: bool = True,
    ) -> GuidedStatusResponse:
        """Return beginner-friendly progress and automatically verify + discover tools when ready."""
        job_row = repositories.get_job(db, job_id)
        job = ExecutionJobRead.model_validate(job_row)

        if job.status in {"pending", "queued", "agent_connected", "validating", "installing"}:
            return GuidedStatusResponse(
                job=job,
                stage="installing",
                progress_percent=max(15, min(65, job.progress_pct or 35)),
                plain_message="Installing integration packages safely on your computer...",
            )

        if job.status in {"configuring", "verifying"}:
            return GuidedStatusResponse(
                job=job,
                stage="configuring" if job.status == "configuring" else "verifying",
                progress_percent=max(70, min(88, job.progress_pct or 75)),
                plain_message="Applying configuration and verifying your setup...",
            )

        if job.status == "cancelled":
            return GuidedStatusResponse(
                job=job,
                stage="cancelled",
                progress_percent=0,
                plain_message="Installation was cancelled.",
            )

        if job.status in {"failed", "requires_user_action"}:
            error_msg = job.error_message or "Installation could not be completed."
            return GuidedStatusResponse(
                job=job,
                stage="failed",
                progress_percent=0,
                plain_message="Setup hit a snag. Review the suggested fix below.",
                recovery_hints=_build_recovery_hints_from_error(error_msg),
                error=error_msg,
            )

        # Completed / succeeded: automatically verify connection and discover tools!
        server_id = job.server_id
        if server_id is None and job.setup_plan_id is not None:
            plan_row: SetupPlan | None = db.get(SetupPlan, job.setup_plan_id)
            if plan_row is not None:
                server_id = plan_row.server_id

        health_status: str | None = None
        tools = []
        recovery_hints: list[GuidedRecoveryHint] = []

        if server_id is not None and finalize:
            runtime_svc = self._get_runtime_service()
            try:
                health_res = await runtime_svc.trigger_health_check(
                    db,
                    server_id,
                    McpHealthTriggerRequest(project_id=job.project_id),
                )
                health_status = health_res.connection_status
            except (AppError, RuntimeError, ValueError, OSError) as exc:
                logger.info("Auto health check skipped or failed after install: %s", exc)
                recovery_hints.extend(_build_recovery_hints_from_error(str(exc)))

            try:
                tools_res = await runtime_svc.discover_tools(
                    db,
                    server_id,
                    McpToolsDiscoverRequest(project_id=job.project_id),
                )
                tools = tools_res.tools
            except (AppError, RuntimeError, ValueError, OSError) as exc:
                logger.info("Auto tool discovery skipped or failed after install: %s", exc)
                try:
                    tools = runtime_svc.list_tools(db, server_id).tools
                except (AppError, RuntimeError, ValueError):
                    tools = []

        return GuidedStatusResponse(
            job=job,
            stage="ready",
            progress_percent=100,
            plain_message=(
                f"All set! Your integration is connected with {len(tools)} available tools."
                if tools
                else "Installation complete! Your integration is ready in the AI Assistant."
            ),
            health_status=health_status or "connected",
            tools_discovered_count=len(tools),
            tools=tools,
            recovery_hints=recovery_hints,
        )
