-- ============================================================================
-- Universal MCP Agent — Local Agents & Execution Jobs Migration (Phase 7)
-- File:   database/supabase/migrations/0005_local_agents_execution.sql
-- Target: Supabase PostgreSQL 15+
--
-- Additive, idempotent migration introducing public.local_agents and extending
-- public.execution_jobs with Phase 7 execution tracking, progress, logs, and
-- linkage columns. Never modifies migrations 0001-0004.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. local_agents
--    Tracks paired local companion agents, their capabilities, and heartbeat
--    status. Never stores agent tokens or user secrets.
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

-- Enable Row Level Security with no unrestricted public/anon policies so
-- Supabase PostgREST public access remains denied by default.
ALTER TABLE public.local_agents ENABLE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 2. Extend public.execution_jobs with Phase 7 tracking columns
-- ----------------------------------------------------------------------------
ALTER TABLE public.execution_jobs
    ADD COLUMN IF NOT EXISTS setup_plan_id UUID
        REFERENCES public.setup_plans (id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS server_id UUID
        REFERENCES public.mcp_servers (id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS agent_id TEXT
        REFERENCES public.local_agents (id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS current_step TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS progress_pct INTEGER NOT NULL DEFAULT 0
        CHECK (progress_pct >= 0 AND progress_pct <= 100),
    ADD COLUMN IF NOT EXISTS logs JSONB NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(logs) = 'array'),
    ADD COLUMN IF NOT EXISTS error_message TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS started_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ;

-- Drop any existing CHECK constraint specifically constraining the status column
-- (avoiding approval_status or unrelated constraints), then add the expanded
-- Phase 7 + legacy status constraint.
DO $$
DECLARE
    constraint_rec RECORD;
    status_attnum SMALLINT;
BEGIN
    SELECT a.attnum
      INTO status_attnum
      FROM pg_catalog.pg_attribute a
     WHERE a.attrelid = 'public.execution_jobs'::regclass
       AND a.attname = 'status'
       AND NOT a.attisdropped;

    IF status_attnum IS NOT NULL THEN
        FOR constraint_rec IN
            SELECT c.conname
              FROM pg_catalog.pg_constraint c
             WHERE c.conrelid = 'public.execution_jobs'::regclass
               AND c.contype = 'c'
               AND c.conkey = ARRAY[status_attnum]
        LOOP
            EXECUTE format(
                'ALTER TABLE public.execution_jobs DROP CONSTRAINT %I',
                constraint_rec.conname
            );
        END LOOP;
    END IF;
END;
$$;

ALTER TABLE public.execution_jobs
    ADD CONSTRAINT execution_jobs_status_check
    CHECK (status IN (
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
    ));

CREATE INDEX IF NOT EXISTS idx_execution_jobs_setup_plan_id
    ON public.execution_jobs (setup_plan_id);
CREATE INDEX IF NOT EXISTS idx_execution_jobs_server_id
    ON public.execution_jobs (server_id);
CREATE INDEX IF NOT EXISTS idx_execution_jobs_agent_id
    ON public.execution_jobs (agent_id);
