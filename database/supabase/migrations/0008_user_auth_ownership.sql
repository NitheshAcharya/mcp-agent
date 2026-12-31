-- ============================================================================
-- Universal MCP Agent — User Auth Ownership (Phase 10)
-- File:   database/supabase/migrations/0008_user_auth_ownership.sql
-- Target: Supabase PostgreSQL 15+
--
-- Additive, idempotent migration adding user_id ownership to public.projects
-- referencing auth.users(id) for per-user project isolation.
-- ============================================================================

ALTER TABLE public.projects
    ADD COLUMN IF NOT EXISTS user_id UUID
        REFERENCES auth.users (id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS idx_projects_user_id
    ON public.projects (user_id);
