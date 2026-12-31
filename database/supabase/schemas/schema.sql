-- ============================================================================
-- Universal MCP Agent — Canonical Target Schema (Phase 7)
-- File:   database/supabase/schemas/schema.sql
-- Target: Supabase PostgreSQL 15+
--
-- This file represents the current complete target schema and mirrors
-- migrations/0001_initial_schema.sql through
-- migrations/0005_local_agents_execution.sql. For versioned database
-- deployments, apply files in database/supabase/migrations/ in order.
-- ============================================================================

-- Ensure pgcrypto is available for gen_random_uuid().
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ----------------------------------------------------------------------------
-- Reusable trigger function: maintain updated_at on row updates
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

-- ----------------------------------------------------------------------------
-- 1. projects
--    Stores user workspaces, natural-language goals, and lifecycle status.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL
        CHECK (char_length(btrim(name)) > 0 AND char_length(name) <= 160),
    description TEXT NOT NULL DEFAULT '',
    project_type TEXT NOT NULL DEFAULT 'general'
        CHECK (project_type IN (
            'general',
            'web_app',
            'backend_api',
            'data_pipeline',
            'design_system',
            'automation',
            'cli_tool'
        )),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('draft', 'active', 'archived')),
    natural_language_prompt TEXT NOT NULL DEFAULT '',
    development_goal TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

DROP TRIGGER IF EXISTS trg_projects_set_updated_at ON public.projects;
CREATE TRIGGER trg_projects_set_updated_at
    BEFORE UPDATE ON public.projects
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX IF NOT EXISTS idx_projects_updated_at
    ON public.projects (updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_projects_status
    ON public.projects (status);
CREATE INDEX IF NOT EXISTS idx_projects_project_type
    ON public.projects (project_type);

-- ----------------------------------------------------------------------------
-- 2. mcp_servers
--    Global catalog of discoverable MCP server metadata.
--    Never stores user secrets, tokens, or machine-specific install state.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.mcp_servers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL
        CHECK (char_length(btrim(name)) > 0),
    description TEXT NOT NULL DEFAULT '',
    package_name TEXT NOT NULL UNIQUE
        CHECK (char_length(btrim(package_name)) > 0),
    runtime TEXT NOT NULL DEFAULT 'node'
        CHECK (runtime IN ('node', 'python', 'docker', 'binary', 'remote')),
    transport TEXT NOT NULL DEFAULT 'stdio'
        CHECK (transport IN ('stdio', 'http-sse', 'streamable-http')),
    source_url TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'Development'
        CHECK (category IN ('Development', 'Database', 'Design', 'Productivity')),
    capabilities JSONB NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(capabilities) = 'array'),
    verified_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verified_status IN ('verified', 'community', 'unverified', 'deprecated')),
    registry_identifier TEXT,
    title TEXT NOT NULL DEFAULT '',
    version TEXT NOT NULL DEFAULT '',
    repository_url TEXT NOT NULL DEFAULT '',
    documentation_url TEXT NOT NULL DEFAULT '',
    install_metadata JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(install_metadata) = 'object'),
    registry_source TEXT NOT NULL DEFAULT 'catalog_seed'
        CHECK (char_length(btrim(registry_source)) > 0),
    last_discovered_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_mcp_servers_category
    ON public.mcp_servers (category);
CREATE INDEX IF NOT EXISTS idx_mcp_servers_verified_status
    ON public.mcp_servers (verified_status);
CREATE INDEX IF NOT EXISTS idx_mcp_servers_capabilities_gin
    ON public.mcp_servers USING GIN (capabilities);
CREATE UNIQUE INDEX IF NOT EXISTS uq_mcp_servers_registry_identifier
    ON public.mcp_servers (registry_identifier)
    WHERE registry_identifier IS NOT NULL;

-- ----------------------------------------------------------------------------
-- 3. installations
--    Tracks device-level installation state for an MCP server.
--    Shared across projects; protected by ON DELETE RESTRICT from mcp_servers.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.installations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id TEXT NOT NULL
        CHECK (char_length(btrim(device_id)) > 0),
    server_id UUID NOT NULL
        REFERENCES public.mcp_servers (id) ON DELETE RESTRICT,
    installation_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (installation_status IN (
            'pending',
            'installed',
            'failed',
            'uninstalled',
            'outdated'
        )),
    installed_version TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_installations_device_server UNIQUE (device_id, server_id)
);

DROP TRIGGER IF EXISTS trg_installations_set_updated_at ON public.installations;
CREATE TRIGGER trg_installations_set_updated_at
    BEFORE UPDATE ON public.installations
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX IF NOT EXISTS idx_installations_server_id
    ON public.installations (server_id);
CREATE INDEX IF NOT EXISTS idx_installations_device_id
    ON public.installations (device_id);
CREATE INDEX IF NOT EXISTS idx_installations_status
    ON public.installations (installation_status);

-- ----------------------------------------------------------------------------
-- 4. project_integrations
--    Join entity linking a project to a device-level installation with
--    project-scoped enablement, permissions, and configuration state.
--
--    Deletion semantics:
--      - Deleting a project cascades ONLY to its project_integrations rows
--        (ON DELETE CASCADE on project_id). It NEVER deletes the underlying
--        device-level installation or the global mcp_servers catalog entry,
--        because installations are shared across projects and managed on the
--        host device independently of any single workspace.
--      - Deleting an installation is restricted while any project still
--        references it (ON DELETE RESTRICT on installation_id), preventing
--        orphaned or silently broken project configurations.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.project_integrations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL
        REFERENCES public.projects (id) ON DELETE CASCADE,
    installation_id UUID NOT NULL
        REFERENCES public.installations (id) ON DELETE RESTRICT,
    enabled BOOLEAN NOT NULL DEFAULT true,
    permissions JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(permissions) = 'object'),
    configuration_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (configuration_status IN (
            'pending',
            'configured',
            'needs_attention',
            'disabled'
        )),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_project_integrations_project_installation
        UNIQUE (project_id, installation_id)
);

DROP TRIGGER IF EXISTS trg_project_integrations_set_updated_at ON public.project_integrations;
CREATE TRIGGER trg_project_integrations_set_updated_at
    BEFORE UPDATE ON public.project_integrations
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX IF NOT EXISTS idx_project_integrations_project_id
    ON public.project_integrations (project_id);
CREATE INDEX IF NOT EXISTS idx_project_integrations_installation_id
    ON public.project_integrations (installation_id);
CREATE INDEX IF NOT EXISTS idx_project_integrations_enabled
    ON public.project_integrations (enabled);

-- ----------------------------------------------------------------------------
-- 5. execution_jobs
--    Tracks asynchronous analysis, discovery, planning, install, sync, and
--    health-check jobs. Preserved with project_id = NULL if a project is
--    deleted so historical execution records remain auditable.
--    Includes Phase 7 tracking columns (mirrors
--    migrations/0005_local_agents_execution.sql).
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.local_agents (
    id TEXT PRIMARY KEY
        CHECK (char_length(btrim(id)) > 0),
    name TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'offline'
        CHECK (status IN ('online', 'offline', 'busy')),
    agent_version TEXT NOT NULL DEFAULT '',
    os_info TEXT NOT NULL DEFAULT '',
    capabilities JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(capabilities) = 'object'),
    last_heartbeat_at TIMESTAMPTZ,
    connected_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

DROP TRIGGER IF EXISTS trg_local_agents_set_updated_at ON public.local_agents;
CREATE TRIGGER trg_local_agents_set_updated_at
    BEFORE UPDATE ON public.local_agents
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX IF NOT EXISTS idx_local_agents_status
    ON public.local_agents (status);

ALTER TABLE public.local_agents ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.execution_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID
        REFERENCES public.projects (id) ON DELETE SET NULL,
    setup_plan_id UUID,
    server_id UUID
        REFERENCES public.mcp_servers (id) ON DELETE SET NULL,
    agent_id TEXT
        REFERENCES public.local_agents (id) ON DELETE SET NULL,
    job_type TEXT NOT NULL
        CHECK (job_type IN (
            'requirement_analysis',
            'mcp_discovery',
            'setup_plan',
            'installation',
            'config_sync',
            'health_check'
        )),
    status TEXT NOT NULL DEFAULT 'queued'
        CONSTRAINT execution_jobs_status_check CHECK (status IN (
            'pending',
            'queued',
            'agent_connected',
            'validating',
            'installing',
            'configuring',
            'verifying',
            'completed',
            'failed',
            'cancelled',
            'requires_user_action',
            'running',
            'succeeded'
        )),
    approval_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (approval_status IN ('not_required', 'pending', 'approved', 'rejected')),
    current_step TEXT NOT NULL DEFAULT '',
    progress_pct INTEGER NOT NULL DEFAULT 0
        CHECK (progress_pct >= 0 AND progress_pct <= 100),
    logs JSONB NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(logs) = 'array'),
    error_message TEXT NOT NULL DEFAULT '',
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    result JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(result) = 'object'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

DROP TRIGGER IF EXISTS trg_execution_jobs_set_updated_at ON public.execution_jobs;
CREATE TRIGGER trg_execution_jobs_set_updated_at
    BEFORE UPDATE ON public.execution_jobs
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX IF NOT EXISTS idx_execution_jobs_project_id
    ON public.execution_jobs (project_id);
CREATE INDEX IF NOT EXISTS idx_execution_jobs_setup_plan_id
    ON public.execution_jobs (setup_plan_id);
CREATE INDEX IF NOT EXISTS idx_execution_jobs_server_id
    ON public.execution_jobs (server_id);
CREATE INDEX IF NOT EXISTS idx_execution_jobs_agent_id
    ON public.execution_jobs (agent_id);
CREATE INDEX IF NOT EXISTS idx_execution_jobs_status
    ON public.execution_jobs (status);
CREATE INDEX IF NOT EXISTS idx_execution_jobs_created_at
    ON public.execution_jobs (created_at DESC);

-- ----------------------------------------------------------------------------
-- 6. activity_logs
--    Append-only audit trail for workspace and system events.
--    Retained with project_id = NULL if the referenced project is deleted.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.activity_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID
        REFERENCES public.projects (id) ON DELETE SET NULL,
    event_type TEXT NOT NULL
        CHECK (char_length(btrim(event_type)) > 0),
    description TEXT NOT NULL DEFAULT '',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(metadata) = 'object'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_activity_logs_project_id
    ON public.activity_logs (project_id);
CREATE INDEX IF NOT EXISTS idx_activity_logs_event_type
    ON public.activity_logs (event_type);
CREATE INDEX IF NOT EXISTS idx_activity_logs_created_at
    ON public.activity_logs (created_at DESC);

-- ----------------------------------------------------------------------------
-- Row Level Security (RLS)
--
-- Version 1 is single-user with NO authentication enabled. All database reads
-- and writes happen exclusively through the FastAPI backend using server-side
-- PostgreSQL credentials (DATABASE_URL).
--
-- RLS is intentionally enabled on every table with NO permissive public
-- (USING (true)) policies so that Supabase PostgREST public/anon API access
-- remains DENIED BY DEFAULT. Do not add anon/public USING (true) policies.
-- When multi-user authentication is introduced in a future phase, add scoped
-- auth.uid() policies here via a new versioned migration.
-- ----------------------------------------------------------------------------
ALTER TABLE public.projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mcp_servers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.installations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.project_integrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.execution_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.activity_logs ENABLE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 7. project_analyses (Phase 4 — mirrors migrations/0002_project_analyses.sql)
--    Stores validated structured AI requirement analyses for a project.
--    Cascades on project deletion; never stores credentials or raw secrets.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.project_analyses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL
        REFERENCES public.projects (id) ON DELETE CASCADE,
    analysis JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(analysis) = 'object'),
    provider TEXT NOT NULL
        CHECK (char_length(btrim(provider)) > 0),
    model_name TEXT NOT NULL
        CHECK (char_length(btrim(model_name)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_project_analyses_project_id
    ON public.project_analyses (project_id);
CREATE INDEX IF NOT EXISTS idx_project_analyses_created_at
    ON public.project_analyses (created_at DESC);

ALTER TABLE public.project_analyses ENABLE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 8. project_recommendations (Phase 5 — mirrors
--    migrations/0003_mcp_discovery_recommendations.sql)
--    Stores ranked, explainable MCP server recommendations per project.
--    Deleting a project cascades to its recommendations without deleting
--    shared mcp_servers catalog entries.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.project_recommendations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL
        REFERENCES public.projects (id) ON DELETE CASCADE,
    analysis_id UUID
        REFERENCES public.project_analyses (id) ON DELETE SET NULL,
    server_id UUID NOT NULL
        REFERENCES public.mcp_servers (id) ON DELETE CASCADE,
    score NUMERIC(5,2) NOT NULL
        CHECK (score >= 0 AND score <= 100),
    rank INTEGER NOT NULL
        CHECK (rank >= 1),
    match_type TEXT NOT NULL DEFAULT 'partial'
        CHECK (match_type IN ('full', 'partial')),
    matched_capabilities JSONB NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(matched_capabilities) = 'array'),
    missing_capabilities JSONB NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(missing_capabilities) = 'array'),
    score_breakdown JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(score_breakdown) = 'object'),
    explanation TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_project_recommendations_project_rank
    ON public.project_recommendations (project_id, rank);
CREATE INDEX IF NOT EXISTS idx_project_recommendations_analysis_id
    ON public.project_recommendations (analysis_id);
CREATE INDEX IF NOT EXISTS idx_project_recommendations_server_id
    ON public.project_recommendations (server_id);
CREATE INDEX IF NOT EXISTS idx_project_recommendations_created_at
    ON public.project_recommendations (created_at DESC);

ALTER TABLE public.project_recommendations ENABLE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 9. setup_plans (Phase 6 — mirrors migrations/0004_setup_plans.sql)
--    Stores validated, read-only MCP setup plans, non-secret user config, and
--    human approval history per (project_id, server_id). Deleting a project
--    cascades to its setup plans without deleting shared mcp_servers entries.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.setup_plans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL
        REFERENCES public.projects (id) ON DELETE CASCADE,
    server_id UUID NOT NULL
        REFERENCES public.mcp_servers (id) ON DELETE CASCADE,
    analysis_id UUID
        REFERENCES public.project_analyses (id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN (
            'draft',
            'needs_information',
            'under_review',
            'approved',
            'rejected'
        )),
    setup_complexity TEXT NOT NULL DEFAULT 'medium'
        CHECK (setup_complexity IN ('low', 'medium', 'high')),
    installation_method TEXT NOT NULL DEFAULT 'unknown'
        CHECK (installation_method IN ('npm', 'pypi', 'docker', 'remote', 'unknown')),
    plan_data JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(plan_data) = 'object'),
    user_config JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(user_config) = 'object'),
    approval_history JSONB NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(approval_history) = 'array'),
    approval_notes TEXT NOT NULL DEFAULT '',
    approved_at TIMESTAMPTZ,
    rejected_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_setup_plans_project_server UNIQUE (project_id, server_id)
);

DROP TRIGGER IF EXISTS trg_setup_plans_set_updated_at ON public.setup_plans;
CREATE TRIGGER trg_setup_plans_set_updated_at
    BEFORE UPDATE ON public.setup_plans
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX IF NOT EXISTS idx_setup_plans_project_id
    ON public.setup_plans (project_id);
CREATE INDEX IF NOT EXISTS idx_setup_plans_status
    ON public.setup_plans (status);
CREATE INDEX IF NOT EXISTS idx_setup_plans_updated_at
    ON public.setup_plans (updated_at DESC);

ALTER TABLE public.setup_plans ENABLE ROW LEVEL SECURITY;

-- Add Phase 7 FK from execution_jobs.setup_plan_id once setup_plans exists.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM pg_catalog.pg_constraint
         WHERE conname = 'fk_execution_jobs_setup_plan_id'
           AND conrelid = 'public.execution_jobs'::regclass
    ) THEN
        ALTER TABLE public.execution_jobs
            ADD CONSTRAINT fk_execution_jobs_setup_plan_id
            FOREIGN KEY (setup_plan_id)
            REFERENCES public.setup_plans (id)
            ON DELETE SET NULL;
    END IF;
END;
$$;
