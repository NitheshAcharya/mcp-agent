# Getting Started

This guide covers environment configuration, database migrations, 3-terminal startup (Windows PowerShell), test commands, and quick troubleshooting for **Universal MCP Agent**.

## Prerequisites

- **Python** 3.11+ (with `uv` or `pip`)
- **Node.js** 20+ (and `npm.cmd` on Windows PowerShell)
- **Supabase PostgreSQL** project (or compatible PostgreSQL 15+)
- Optional for live AI analysis (Phase 4): local [Ollama](https://ollama.com) or an OpenAI API key

## 1. Environment Variables

Copy each service's `.env.example` to `.env` (or place shared variables in a root `.env` — never commit real secrets).

> **Precedence:** Backend loads `(.env at repo root, backend/.env)`, so `backend/.env` overrides matching keys in the root `.env`.

### Backend (`backend/.env.example`)

| Group | Variables | Notes |
| --- | --- | --- |
| Server | `APP_ENV`, `LOG_LEVEL`, `BACKEND_HOST`, `BACKEND_PORT`, `API_V1_PREFIX`, `CORS_ORIGINS` | Defaults: `127.0.0.1:8000`, `/api/v1`, Vite origins on `:5173`. |
| Database | `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` | Keep real values out of git. `postgres://` and `postgresql://` are normalized to `postgresql+psycopg://`. |
| DB Tuning | `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_CONNECT_TIMEOUT`, `DB_ECHO`, `DB_DISABLE_PREPARED_STATEMENTS`, `DEFAULT_DEVICE_ID` | Set `DB_DISABLE_PREPARED_STATEMENTS=true` for Supabase Supavisor transaction pooler (port `6543`). |
| AI (Phase 4) | `AI_DEFAULT_PROVIDER`, `AI_REQUEST_TIMEOUT_SECONDS`, `OLLAMA_BASE_URL`, `OLLAMA_DEFAULT_MODEL`, `OPENAI_API_KEY`, `OPENAI_DEFAULT_MODEL`, `OPENAI_BASE_URL` | Defaults to `ollama` at `http://127.0.0.1:11434`. |
| Registry (Phase 5) | `MCP_REGISTRY_BASE_URL`, `MCP_REGISTRY_TIMEOUT_SECONDS`, `MCP_REGISTRY_CACHE_TTL_SECONDS`, `MCP_REGISTRY_MAX_PAGES`, `MCP_REGISTRY_PAGE_LIMIT` | Public metadata API (`https://registry.modelcontextprotocol.io`). |
| Local Agent (Phase 7) | `LOCAL_AGENT_TOKEN`, `LOCAL_AGENT_HEARTBEAT_INTERVAL_SECONDS` | Generate a strong random shared token; must match Local Agent. |

### Frontend (`frontend/.env.example`)

- `VITE_API_BASE_URL` (default `http://127.0.0.1:8000/api/v1`) — public to the browser; **never** put secrets here.

### Local Agent (`local-agent/.env.example`)

- `BACKEND_API_URL`, `BACKEND_WS_URL` (optional; derived from `BACKEND_API_URL` + `/agents/ws`)
- `AGENT_ID`, `AGENT_NAME`, `AGENT_VERSION`, `LOCAL_AGENT_TOKEN` (must match backend)
- `HEARTBEAT_INTERVAL_SECONDS`, `RECONNECT_BASE_DELAY_SECONDS`, `RECONNECT_MAX_DELAY_SECONDS`, `EXECUTION_TIMEOUT_SECONDS`
- `INSTALL_BASE_DIR`, `CONFIG_BACKUP_DIR` (blank defaults to `~/.universal-mcp-agent/servers` and `.../backups`)
- `DEFAULT_TARGET_CLIENT` (`vscode` | `claude_desktop` | `cursor`), `ALLOW_NPM_INSTALL`, `ALLOW_PYPI_INSTALL`, `ALLOW_DOCKER_PULL`, `ALLOWED_NPM_SCOPES`

## 2. Database Migrations

Apply SQL migrations in `database/supabase/migrations/` **in order** using the Supabase SQL Editor or Supabase CLI (`supabase db push`):

1. `0001_initial_schema.sql` — Core tables (`projects`, `mcp_servers`, `installations`, `project_integrations`, `execution_jobs`, `activity_logs`) with RLS enabled.
2. `0002_project_analyses.sql` — Adds `project_analyses` (RLS enabled).
3. `0003_mcp_discovery_recommendations.sql` — Adds discovery columns to `mcp_servers` and creates `project_recommendations` (RLS enabled).
4. `0004_setup_plans.sql` — Adds `setup_plans` with approval/status constraints and `updated_at` trigger (RLS enabled).
5. `0005_local_agents_execution.sql` — Adds `local_agents` (RLS enabled) and extends `execution_jobs` with Phase 7 tracking columns and statuses.

Optional catalog seed: run `database/supabase/seed/0001_mcp_servers_seed.sql`.

## 3. Install Dependencies (One-Time)

```powershell
# Backend
cd backend
uv venv
uv pip install -e ".[dev]"

# Frontend (use npm.cmd on Windows PowerShell)
cd ..\frontend
npm.cmd install

# Local Agent
cd ..\local-agent
uv venv
uv pip install -e ".[dev]"
```

## 4. Start All 3 Services (Windows PowerShell)

Ensure `LOCAL_AGENT_TOKEN` matches between Backend and Local Agent, then start each app in its own terminal from the repo root:

**Terminal 1 — Backend (`http://127.0.0.1:8000`):**
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend (`http://localhost:5173`):**
```powershell
cd frontend
npm.cmd run dev
```

**Terminal 3 — Local Agent (outbound WS to `/api/v1/agents/ws`):**
```powershell
cd local-agent
.\.venv\Scripts\python.exe -m local_agent.main
```

Verify connectivity at `GET http://127.0.0.1:8000/api/v1/health` and `GET http://127.0.0.1:8000/api/v1/agents/status`.

## 5. Testing & Verification

All automated tests run offline / isolated (mocked providers, registry, WebSocket, and SQLite where applicable).

```powershell
# Backend tests & lint
cd backend
.\.venv\Scripts\pytest.exe -v tests
.\.venv\Scripts\ruff.exe check app tests

# Local Agent tests & lint
cd ..\local-agent
.\.venv\Scripts\pytest.exe -v tests
.\.venv\Scripts\ruff.exe check src tests

# Frontend unit tests (Vitest + RTL) & type-checked production build
cd ..\frontend
npm.cmd test
npm.cmd run build
```

## 6. Deploy the Frontend to Vercel

The frontend includes Vercel build configuration (`vercel.json` at the repo root and in `frontend/`). Set `VITE_API_BASE_URL` to your publicly hosted FastAPI backend and add the Vercel origin to backend `CORS_ORIGINS`. See [Vercel Deployment](./vercel-deployment.md) for step-by-step instructions. The backend and Local Agent remain hosted separately because Vercel Functions do not support the Local Agent WebSocket execution model.

## Troubleshooting

| Issue | Fix |
| --- | --- |
| **`npm` blocked by PowerShell execution policy** | Use `npm.cmd` instead of `npm` (e.g., `npm.cmd run dev`, `npm.cmd test`, `npm.cmd run build`). |
| **Root `.env` ignored or stale value used** | Backend loads repo-root `.env` first and `backend/.env` second (override). Check both files for duplicate keys like `DATABASE_URL` or `LOCAL_AGENT_TOKEN`. Restart uvicorn after edits. |
| **Supabase TLS / connection timeout or prepared-statement errors** | Verify `DATABASE_URL` includes `sslmode=require` (or Supabase's pooler URI), increase `DB_CONNECT_TIMEOUT`, and set `DB_DISABLE_PREPARED_STATEMENTS=true` when using Supavisor transaction pooling on port `6543`. |
| **Local Agent rejected with WebSocket close `4401`** | `LOCAL_AGENT_TOKEN` is unset on the backend or does not match `local-agent/.env`. Ensure both define the exact same non-empty token and restart both processes. |
| **Frontend shows "Database Not Configured" / "Backend Unreachable"** | Confirm Terminal 1 is running on `127.0.0.1:8000`, `CORS_ORIGINS` includes your frontend origin, and `DATABASE_URL` is set in `backend/.env`. |
