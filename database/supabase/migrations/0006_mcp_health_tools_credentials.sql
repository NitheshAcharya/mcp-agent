-- ============================================================================
-- Universal MCP Agent — MCP Health, Tools & Credential Metadata (Phase 8)
-- File:   database/supabase/migrations/0006_mcp_health_tools_credentials.sql
-- Target: Supabase PostgreSQL 15+
--
-- Additive, idempotent migration extending public.installations with runtime
-- health, tool count, and non-secret credential requirement metadata, and
-- introducing public.mcp_health_checks and public.mcp_tools.
-- Never modifies migrations 0001-0005. Never stores secret values.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Extend public.installations with Phase 8 runtime status columns
-- ----------------------------------------------------------------------------
ALTER TABLE public.installations
    ADD COLUMN IF NOT EXISTS connection_status TEXT NOT NULL DEFAULT 'disconnected'
        CHECK (connection_status IN ('connected', 'disconnected', 'unhealthy')),
    ADD COLUMN IF NOT EXISTS health_message TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS last_health_check_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS last_healthy_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS tools_count INTEGER NOT NULL DEFAULT 0
        CHECK (tools_count >= 0),
    ADD COLUMN IF NOT EXISTS tools_last_synced_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS credential_requirements JSONB NOT NULL DEFAULT '[]'::jsonb
        CHECK (jsonb_typeof(credential_requirements) = 'array');

-- ----------------------------------------------------------------------------
-- 2. mcp_health_checks
--    Append-only history of MCP server connectivity and health checks.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.mcp_health_checks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    installation_id UUID NOT NULL
        REFERENCES public.installations (id) ON DELETE CASCADE,
    agent_id TEXT
        REFERENCES public.local_agents (id) ON DELETE SET NULL,
    connection_status TEXT NOT NULL
        CHECK (connection_status IN ('connected', 'disconnected', 'unhealthy')),
    transport TEXT NOT NULL DEFAULT '',
    latency_ms INTEGER
        CHECK (latency_ms IS NULL OR latency_ms >= 0),
    initialized_ok BOOLEAN NOT NULL DEFAULT false,
    error_message TEXT NOT NULL DEFAULT '',
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_mcp_health_checks_installation_checked
    ON public.mcp_health_checks (installation_id, checked_at DESC);
CREATE INDEX IF NOT EXISTS idx_mcp_health_checks_connection_status
    ON public.mcp_health_checks (connection_status);

ALTER TABLE public.mcp_health_checks ENABLE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 3. mcp_tools
--    Discovered MCP tool schemas and discovery status per server.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.mcp_tools (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    server_id UUID NOT NULL
        REFERENCES public.mcp_servers (id) ON DELETE CASCADE,
    installation_id UUID
        REFERENCES public.installations (id) ON DELETE SET NULL,
    tool_name TEXT NOT NULL
        CHECK (char_length(btrim(tool_name)) > 0),
    description TEXT NOT NULL DEFAULT '',
    input_schema JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(input_schema) = 'object'),
    discovery_status TEXT NOT NULL DEFAULT 'discovered'
        CHECK (discovery_status IN ('discovered', 'stale', 'unavailable')),
    discovered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_mcp_tools_server_tool UNIQUE (server_id, tool_name)
);

DROP TRIGGER IF EXISTS trg_mcp_tools_set_updated_at ON public.mcp_tools;
CREATE TRIGGER trg_mcp_tools_set_updated_at
    BEFORE UPDATE ON public.mcp_tools
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX IF NOT EXISTS idx_mcp_tools_server_id
    ON public.mcp_tools (server_id);
CREATE INDEX IF NOT EXISTS idx_mcp_tools_installation_id
    ON public.mcp_tools (installation_id);

ALTER TABLE public.mcp_tools ENABLE ROW LEVEL SECURITY;
