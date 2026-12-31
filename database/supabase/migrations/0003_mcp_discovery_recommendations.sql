-- ============================================================================
-- Universal MCP Agent — MCP Discovery & Recommendations Migration (Phase 5)
-- File:   database/supabase/migrations/0003_mcp_discovery_recommendations.sql
-- Target: Supabase PostgreSQL 15+
--
-- Additive, idempotent migration extending public.mcp_servers with discovery
-- metadata and introducing public.project_recommendations to persist ranked
-- server recommendations linked to a project and optional AI analysis.
-- Never modifies or drops existing Phase 3 or Phase 4 migrations.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Extend public.mcp_servers with additive discovery metadata columns
-- ----------------------------------------------------------------------------
ALTER TABLE public.mcp_servers
    ADD COLUMN IF NOT EXISTS registry_identifier TEXT;

ALTER TABLE public.mcp_servers
    ADD COLUMN IF NOT EXISTS title TEXT NOT NULL DEFAULT '';

ALTER TABLE public.mcp_servers
    ADD COLUMN IF NOT EXISTS version TEXT NOT NULL DEFAULT '';

ALTER TABLE public.mcp_servers
    ADD COLUMN IF NOT EXISTS repository_url TEXT NOT NULL DEFAULT '';

ALTER TABLE public.mcp_servers
    ADD COLUMN IF NOT EXISTS documentation_url TEXT NOT NULL DEFAULT '';

ALTER TABLE public.mcp_servers
    ADD COLUMN IF NOT EXISTS install_metadata JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(install_metadata) = 'object');

ALTER TABLE public.mcp_servers
    ADD COLUMN IF NOT EXISTS registry_source TEXT NOT NULL DEFAULT 'catalog_seed'
        CHECK (char_length(btrim(registry_source)) > 0);

ALTER TABLE public.mcp_servers
    ADD COLUMN IF NOT EXISTS last_discovered_at TIMESTAMPTZ;

CREATE UNIQUE INDEX IF NOT EXISTS uq_mcp_servers_registry_identifier
    ON public.mcp_servers (registry_identifier)
    WHERE registry_identifier IS NOT NULL;

-- ----------------------------------------------------------------------------
-- 2. Create public.project_recommendations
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

-- Enable Row Level Security with no unrestricted public/anon policies so
-- Supabase PostgREST public access remains denied by default.
ALTER TABLE public.project_recommendations ENABLE ROW LEVEL SECURITY;
