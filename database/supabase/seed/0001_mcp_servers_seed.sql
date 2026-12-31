-- ============================================================================
-- Universal MCP Agent — Initial MCP Server Catalog Seed (Phase 3)
-- File: database/supabase/seed/0001_mcp_servers_seed.sql
--
-- IMPORTANT:
--   - This file contains INITIAL CATALOG METADATA ONLY.
--   - It contains NO user credentials, tokens, fake installations, fake
--     execution jobs, or fake live connection claims.
--   - Safe to re-run: uses ON CONFLICT (package_name) DO NOTHING.
-- ============================================================================

INSERT INTO public.mcp_servers (
    name,
    description,
    package_name,
    runtime,
    transport,
    source_url,
    category,
    capabilities,
    verified_status
)
VALUES
    (
        'GitHub Repository MCP',
        'Inspect repositories, pull requests, issues, and workflow run metadata through scoped read/write tools.',
        '@modelcontextprotocol/server-github',
        'node',
        'stdio',
        'https://github.com/modelcontextprotocol/servers',
        'Development',
        '["Pull Requests", "Issue Search", "Code Browsing", "Workflow Status"]'::jsonb,
        'verified'
    ),
    (
        'Local Workspace Filesystem',
        'Sandboxed file reading, directory listing, and pattern search scoped strictly to allowed project folders.',
        '@modelcontextprotocol/server-filesystem',
        'node',
        'stdio',
        'https://github.com/modelcontextprotocol/servers',
        'Development',
        '["Directory Tree", "Safe File Read", "Pattern Search"]'::jsonb,
        'verified'
    ),
    (
        'PostgreSQL Inspector',
        'Read-only SQL schema discovery, table statistics, and EXPLAIN plan inspection for Postgres databases.',
        '@modelcontextprotocol/server-postgres',
        'node',
        'stdio',
        'https://github.com/modelcontextprotocol/servers',
        'Database',
        '["Schema Introspection", "Read-Only SQL", "EXPLAIN Plans"]'::jsonb,
        'verified'
    ),
    (
        'SQLite Local Studio',
        'Inspect local SQLite databases, browse table schemas, and export sample query results.',
        '@modelcontextprotocol/server-sqlite',
        'python',
        'stdio',
        'https://github.com/modelcontextprotocol/servers',
        'Database',
        '["Table Browser", "SQLite Queries", "CSV Preview"]'::jsonb,
        'community'
    ),
    (
        'Figma Design Context',
        'Retrieve frame hierarchy, component variables, and layout metadata from shared Figma files.',
        'universal-mcp/figma-design-context',
        'remote',
        'http-sse',
        '',
        'Design',
        '["Design Tokens", "Component Nodes", "Frame Metadata"]'::jsonb,
        'unverified'
    ),
    (
        'Storybook Component Index',
        'Query component stories, prop tables, and design-token usage from a local Storybook build.',
        'universal-mcp/storybook-component-index',
        'node',
        'http-sse',
        '',
        'Design',
        '["Story Catalog", "Prop Schemas", "A11y Notes"]'::jsonb,
        'unverified'
    ),
    (
        'Linear Issue Tracker',
        'Search engineering issues, inspect sprint cycles, and link technical tasks to project goals.',
        'universal-mcp/linear-issue-tracker',
        'remote',
        'http-sse',
        '',
        'Productivity',
        '["Issue Search", "Cycle Status", "Draft Tickets"]'::jsonb,
        'unverified'
    ),
    (
        'Notion Knowledge Base',
        'Search engineering specs, architecture decisions, and project runbooks stored in Notion.',
        'universal-mcp/notion-knowledge-base',
        'remote',
        'http-sse',
        '',
        'Productivity',
        '["Page Search", "Database Query", "Markdown Export"]'::jsonb,
        'unverified'
    )
ON CONFLICT (package_name) DO NOTHING;
