# Supabase PostgreSQL Database

This directory contains the versioned PostgreSQL schema, canonical schema snapshot, and initial catalog seed data for **Universal MCP Agent** (Phase 3).

## Directory Layout

- `config.toml` — Local Supabase CLI project configuration (`major_version = 15`, `[auth].enabled = false` for Version 1).
- `migrations/0001_initial_schema.sql` — Versioned, idempotent initial migration creating extensions, trigger functions, all 6 tables, constraints, indexes, and RLS flags.
- `schemas/schema.sql` — Canonical declarative snapshot mirroring the current target schema.
- `seed/0001_mcp_servers_seed.sql` — Idempotent initial catalog seed for the 8 discoverable `mcp_servers` metadata records (no user credentials, no fake installations, no fake execution jobs).

## Entity-Relationship Diagram

```mermaid
erDiagram
    projects {
        uuid id PK
        text name
        text description
        text project_type
        text status
        text natural_language_prompt
        text development_goal
        timestamptz created_at
        timestamptz updated_at
    }

    mcp_servers {
        uuid id PK
        text name
        text description
        text package_name UK
        text runtime
        text transport
        text source_url
        text category
        jsonb capabilities
        text verified_status
        timestamptz created_at
    }

    installations {
        uuid id PK
        text device_id
        uuid server_id FK
        text installation_status
        text installed_version
        timestamptz created_at
        timestamptz updated_at
    }

    project_integrations {
        uuid id PK
        uuid project_id FK
        uuid installation_id FK
        boolean enabled
        jsonb permissions
        text configuration_status
        timestamptz created_at
        timestamptz updated_at
    }

    execution_jobs {
        uuid id PK
        uuid project_id FK
        text job_type
        text status
        text approval_status
        jsonb result
        timestamptz created_at
        timestamptz updated_at
    }

    activity_logs {
        uuid id PK
        uuid project_id FK
        text event_type
        text description
        jsonb metadata
        timestamptz created_at
    }

    mcp_servers ||--o{ installations : "installed on devices"
    projects ||--o{ project_integrations : "enables"
    installations ||--o{ project_integrations : "attached to"
    projects |o--o{ execution_jobs : "tracks"
    projects |o--o{ activity_logs : "records"
```

## Foreign Key Deletion Behaviors

| Relationship | Column | `ON DELETE` | Rationale |
| :--- | :--- | :--- | :--- |
| `installations.server_id` -> `mcp_servers.id` | `server_id` | `RESTRICT` | Prevents deleting a global catalog entry while a device installation still references it. |
| `project_integrations.project_id` -> `projects.id` | `project_id` | `CASCADE` | Deleting a project removes only its project-scoped integration links. Shared device `installations` and global `mcp_servers` records are never deleted. |
| `project_integrations.installation_id` -> `installations.id` | `installation_id` | `RESTRICT` | Prevents deleting a device installation while any project still integrates it. |
| `execution_jobs.project_id` -> `projects.id` | `project_id` | `SET NULL` | Preserves job execution history for auditing after a project is deleted. |
| `activity_logs.project_id` -> `projects.id` | `project_id` | `SET NULL` | Preserves activity audit logs after a project is deleted. |

## Unique Constraints & Triggers

- `mcp_servers(package_name)` — Ensures one catalog record per package identifier (also enables idempotent seeding).
- `installations(device_id, server_id)` — Ensures at most one installation record per MCP server per device.
- `project_integrations(project_id, installation_id)` — Prevents duplicate integration attachments within the same project.
- `public.set_updated_at()` — Shared `BEFORE UPDATE` trigger function attached to `projects`, `installations`, `project_integrations`, and `execution_jobs`.

## Row Level Security (RLS) Posture

- RLS is enabled (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`) on all 6 tables:
  `projects`, `mcp_servers`, `installations`, `project_integrations`, `execution_jobs`, `activity_logs`.
- **No permissive public policies (`USING (true)`) are created.**
- Version 1 is single-user with authentication disabled. All database reads and writes occur exclusively through the FastAPI backend using server-side PostgreSQL credentials (`DATABASE_URL`).
- As a result, direct Supabase PostgREST `anon` / public API access remains denied by default.
- When multi-user auth is introduced in a future phase, add scoped `auth.uid()` policies through a new versioned migration.

## Applying the Migration and Seed

### Option A: Supabase Dashboard SQL Editor

1. Open your Supabase project and navigate to **SQL Editor**.
2. Create a new query, paste the contents of `migrations/0001_initial_schema.sql`, and click **Run**.
3. Create a second query, paste the contents of `seed/0001_mcp_servers_seed.sql`, and click **Run**.
4. Verify in **Table Editor** that all 6 tables exist, RLS is enabled on each table, and `mcp_servers` contains 8 rows.

### Option B: Supabase CLI

From `database/supabase/` (with Supabase CLI installed and authenticated):

```bash
# Link your remote project (one-time)
supabase link --project-ref <your-project-ref>

# Apply versioned migrations
supabase db push
```

To apply the seed script to a linked remote database or local PostgreSQL instance using `psql`:

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -1 -f database/supabase/seed/0001_mcp_servers_seed.sql
```

> If applying the migration manually with `psql` instead of `supabase db push`, run it inside a single transaction (`-1`):
>
> ```bash
> psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -1 -f database/supabase/migrations/0001_initial_schema.sql
> ```

## Verification Query

After applying the migration and seed, run this quick check:

```sql
SELECT table_name, rowsecurity
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY table_name;

SELECT count(*) AS seeded_mcp_servers
FROM public.mcp_servers;
```

Expected: all 6 tables present with `rowsecurity = true`, and `seeded_mcp_servers = 8`.
