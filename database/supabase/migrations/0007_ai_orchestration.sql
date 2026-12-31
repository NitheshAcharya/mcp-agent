-- ============================================================================
-- Universal MCP Agent — AI Task Orchestration (Phase 9)
-- File:   database/supabase/migrations/0007_ai_orchestration.sql
-- Target: Supabase PostgreSQL 15+
--
-- Additive, idempotent migration introducing public.agent_task_runs and
-- public.agent_task_steps for AI-planned, approval-gated MCP tool execution.
-- Never modifies migrations 0001-0006. Never stores secret values.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. agent_task_runs
--    Tracks multi-step AI orchestration runs, approval state, and summaries.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.agent_task_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL
        REFERENCES public.projects (id) ON DELETE CASCADE,
    user_task TEXT NOT NULL
        CHECK (char_length(btrim(user_task)) > 0),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN (
            'pending',
            'planning',
            'awaiting_approval',
            'running',
            'completed',
            'failed',
            'cancelled'
        )),
    provider TEXT NOT NULL DEFAULT '',
    model_name TEXT NOT NULL DEFAULT '',
    plan_summary TEXT NOT NULL DEFAULT '',
    execution_plan JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(execution_plan) = 'object'),
    approval_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (approval_status IN ('not_required', 'pending', 'approved', 'rejected')),
    approved_snapshot_hash TEXT NOT NULL DEFAULT '',
    approval_notes TEXT NOT NULL DEFAULT '',
    approved_at TIMESTAMPTZ,
    rejected_at TIMESTAMPTZ,
    current_step_index INTEGER NOT NULL DEFAULT 0
        CHECK (current_step_index >= 0),
    final_summary TEXT NOT NULL DEFAULT '',
    error_message TEXT NOT NULL DEFAULT '',
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

DROP TRIGGER IF EXISTS trg_agent_task_runs_set_updated_at ON public.agent_task_runs;
CREATE TRIGGER trg_agent_task_runs_set_updated_at
    BEFORE UPDATE ON public.agent_task_runs
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX IF NOT EXISTS idx_agent_task_runs_project_created
    ON public.agent_task_runs (project_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_agent_task_runs_status
    ON public.agent_task_runs (status);

ALTER TABLE public.agent_task_runs ENABLE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 2. agent_task_steps
--    Ordered execution steps for an agent_task_run with per-step approval
--    and redacted output persistence.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.agent_task_steps (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL
        REFERENCES public.agent_task_runs (id) ON DELETE CASCADE,
    step_index INTEGER NOT NULL
        CHECK (step_index >= 1),
    title TEXT NOT NULL,
    step_type TEXT NOT NULL DEFAULT 'tool_call'
        CHECK (step_type IN ('tool_call', 'summarize', 'noop')),
    server_id UUID
        REFERENCES public.mcp_servers (id) ON DELETE SET NULL,
    tool_name TEXT NOT NULL DEFAULT '',
    arguments JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(arguments) = 'object'),
    depends_on JSONB NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(depends_on) = 'array'),
    operation_category TEXT NOT NULL DEFAULT 'uncertain'
        CHECK (operation_category IN (
            'read_only',
            'data_modification',
            'destructive',
            'uncertain'
        )),
    requires_approval BOOLEAN NOT NULL DEFAULT true,
    approval_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (approval_status IN ('not_required', 'pending', 'approved', 'rejected')),
    selection_reason TEXT NOT NULL DEFAULT '',
    expected_effect TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN (
            'pending',
            'awaiting_approval',
            'running',
            'completed',
            'failed',
            'cancelled',
            'skipped'
        )),
    output_data JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(output_data) = 'object'),
    raw_text_output TEXT NOT NULL DEFAULT '',
    error_message TEXT NOT NULL DEFAULT '',
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_agent_task_steps_run_step UNIQUE (run_id, step_index)
);

DROP TRIGGER IF EXISTS trg_agent_task_steps_set_updated_at ON public.agent_task_steps;
CREATE TRIGGER trg_agent_task_steps_set_updated_at
    BEFORE UPDATE ON public.agent_task_steps
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX IF NOT EXISTS idx_agent_task_steps_run_step
    ON public.agent_task_steps (run_id, step_index);
CREATE INDEX IF NOT EXISTS idx_agent_task_steps_server_id
    ON public.agent_task_steps (server_id);
CREATE INDEX IF NOT EXISTS idx_agent_task_steps_status
    ON public.agent_task_steps (status);

ALTER TABLE public.agent_task_steps ENABLE ROW LEVEL SECURITY;
