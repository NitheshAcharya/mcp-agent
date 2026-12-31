-- ============================================================================
-- Universal MCP Agent — Setup Plans Migration (Phase 6)
-- File:   database/supabase/migrations/0004_setup_plans.sql
-- Target: Supabase PostgreSQL 15+
--
-- Additive, idempotent migration introducing public.setup_plans to persist
-- validated, read-only MCP setup plans, non-secret user configuration, and
-- human approval history per (project_id, server_id).
-- Never executes commands, stores secrets, or modifies migrations 0001-0003.
-- ============================================================================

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

-- Enable Row Level Security with no unrestricted public/anon policies so
-- Supabase PostgREST public access remains denied by default.
ALTER TABLE public.setup_plans ENABLE ROW LEVEL SECURITY;
