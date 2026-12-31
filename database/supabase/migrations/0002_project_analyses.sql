-- ============================================================================
-- Universal MCP Agent — Project Analyses Migration (Phase 4)
-- File:   database/supabase/migrations/0002_project_analyses.sql
-- Target: Supabase PostgreSQL 15+
--
-- Additive, idempotent migration introducing public.project_analyses to store
-- validated structured AI requirement analyses per project.
-- Never modifies or drops existing Phase 3 objects from 0001_initial_schema.sql.
-- ============================================================================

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

-- Enable Row Level Security with no unrestricted public/anon policies so
-- Supabase PostgREST public access remains denied by default.
ALTER TABLE public.project_analyses ENABLE ROW LEVEL SECURITY;
