-- ============================================================================
-- Universal MCP Agent — Initial Database Schema (Phase 3)
-- Migration: 0001_initial_schema.sql
-- Target:    Supabase PostgreSQL 15+
--
-- Notes:
--   - Designed to be idempotent so it can be re-run safely in SQL Editor.
--   - Row Level Security (RLS) is enabled on all tables with NO public
--     policies. See the RLS section at the bottom of this file.
--   - Deletion of a project cascades ONLY to project_integrations and never
--     deletes shared installations or global mcp_servers catalog records.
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
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_mcp_servers_category
    ON public.mcp_servers (category);
CREATE INDEX IF NOT EXISTS idx_mcp_servers_verified_status
    ON public.mcp_servers (verified_status);
CREATE INDEX IF NOT EXISTS idx_mcp_servers_capabilities_gin
    ON public.mcp_servers USING GIN (capabilities);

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
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.execution_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID
        REFERENCES public.projects (id) ON DELETE SET NULL,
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
        CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
    approval_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (approval_status IN ('not_required', 'pending', 'approved', 'rejected')),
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
