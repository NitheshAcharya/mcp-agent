# Universal MCP Agent

> **SOSC Challenge 3 — Beginner-Friendly AI-Powered MCP Discovery, Setup, Verification & Tool Orchestration Platform**

## Problem Statement

Setting up and managing Model Context Protocol (MCP) servers is complicated for beginners because it requires understanding technical requirements, selecting suitable servers, installing runtime dependencies, configuring credentials, and connecting tools manually.

## Proposed Solution

**Universal MCP Agent** is an AI-powered platform that simplifies MCP server discovery, setup, configuration, connection verification, and tool execution through natural-language interaction.

## Main Objective & Innovation

Allow users to describe what they want to accomplish in plain English instead of manually understanding and configuring every MCP component. The platform combines:

1. **AI-powered requirement analysis** (Ollama local or OpenAI-compatible cloud providers).
2. **Automatic MCP discovery & ranking** from the Official MCP Registry and verified catalog.
3. **Guided 5-step setup planning** with sensible defaults, prerequisite checks, and explicit human approval.
4. **Local Companion Agent execution** over an authenticated outbound WebSocket with OS keyring credential storage (no arbitrary AI-generated shell commands).
5. **Real MCP connection verification & tool discovery** using the official `mcp` Python SDK.
6. **AI tool orchestration** with schema validation, SHA-256 approval binding, and plain-English result summaries.

## Session-Only Storage (No Login, No Supabase, No Persistent Database)

This prototype runs **without user accounts, without Supabase, and without any persistent database**:

- **No login required**: Open the dashboard directly without signup or authentication redirects.
- **No Supabase or SQL database**: All project, analysis, recommendation, setup plan, execution job, and orchestration data is stored **strictly in backend memory**, isolated per browser session via the `X-Session-Id` header.
- **Refreshing starts a fresh workspace**: Reloading the browser generates a new in-memory `X-Session-Id` and clears frontend state, giving you a fresh empty workspace.
- **Backend restart clears all server memory**: Restarting the FastAPI server clears all in-memory session and runtime data.
- **Local Agent authentication is preserved**: `LOCAL_AGENT_TOKEN` is still required in `backend/.env` and `local-agent/.env` so only your authorized Local Companion Agent can connect over WebSocket (`/api/v1/agents/ws`). Never expose `LOCAL_AGENT_TOKEN` to the frontend.

## Architecture Overview

```text
Frontend (React + Vite)
   │  HTTP / REST (JSON + ephemeral X-Session-Id)
   ▼
Backend (Python + FastAPI)  ◄────►  In-Memory SessionStore (cleared on restart)
   │  Authenticated Outbound WebSocket (LOCAL_AGENT_TOKEN)
   ▼
Local Agent (Python)
   └── Safe npm/pypi/docker/remote adapters, OS keyring secrets, MCP SDK health & tool calls
```

### Applications

| Directory | Stack | Responsibility |
| --- | --- | --- |
| `frontend/` | React, Vite, TypeScript | Beginner-friendly Dashboard, 5-step Guided Setup Assistant, AI Agent Workspace, Integrations & Tool Inspector, Activity History, and Settings. |
| `backend/` | Python, FastAPI | Core API, session-isolated in-memory store, AI requirement analysis, MCP discovery & recommendations, setup planning, Local Agent WebSocket hub, and AI task orchestration. |
| `local-agent/` | Python | Lightweight local companion running on the user's machine to install approved MCP servers, store credentials in OS keyring, verify MCP connections, and execute approved tools. |
| `docs/` | Markdown | Architecture decision records, API specifications, and developer guides. |

### Backend Modular Layout

- `backend/app/ai/` — Provider abstraction (Ollama, OpenAI-compatible) and requirement analyzer.
- `backend/app/modules/mcp_discovery/` — Official MCP Registry client and metadata normalizer.
- `backend/app/modules/recommendations/` — Capability matching and transparent recommendation scoring.
- `backend/app/modules/setup_planning/` — Setup metadata researcher, deterministic plan builder, and security checks.
- `backend/app/orchestration/` — AI task planner, `jsonschema` argument validator, operation classifier, SHA-256 approval binding, and result summarizer.
- `backend/app/services/` — Guided setup automation, execution job dispatch, runtime health/tool discovery, and repository abstraction.

### Local Agent Modular Layout

Local machine operations live under `local-agent/src/local_agent/`:

- `core/` — Local runtime settings.
- `communication/` — Protocol layer for exchanging requests/events with the backend (or local UI bridge).
- `config_management/` — Safe reading, backing up, validating, and writing local client configuration files.
- `mcp_client_management/` — Detecting installed MCP clients and their local configuration paths.
- `setup_execution/` — Controlled execution of user-approved setup plans.

## Database (Supabase PostgreSQL)

Version 1 does **not** implement user authentication. Supabase is used strictly as the PostgreSQL database infrastructure for persisting:

- MCP server catalog and capability metadata
- Prompt analysis runs and recommendations
- Generated setup plans and execution logs
- Non-secret configuration metadata and client inventory

Keep all real Supabase keys and database URLs inside untracked `.env` files. Never commit secrets.

## Phase 5: MCP Discovery & Recommendation Engine

### Workflow

```text
Project Requirements (Phase 4 Analysis)
   │
   ▼
MCPRegistryClient (https://registry.modelcontextprotocol.io/v0.1/servers)
   │  Pagination (cursor) + TTL cache + URL validation + normalization + dedup
   ▼
Upsert into public.mcp_servers (additive columns, preserves curated verified entries)
   │
   ▼
RecommendationEngine (hard relevance gate + transparent weighted scoring)
   │
   ▼
Persist ranked rows into public.project_recommendations + activity_logs
   │
   ▼
Frontend Project Workspace (RecommendationsPanel + RecommendationDetailModal)
```

### Registry Integration (`backend/app/modules/mcp_discovery/`)
- Queries the official MCP Registry API (`GET /v0.1/servers`) with `limit`, `cursor`, and `search` (enforcing the registry's ≥3 Unicode character search rule).
- Normalizes `server.json` manifests and `_meta["io.modelcontextprotocol.registry/official"]` status metadata.
- Validates external URLs (`http://` and `https://` only), strips executable shell commands, keeps read-only `install_metadata`, deduplicates by `registry_identifier`, and never falsely labels community entries as `"verified"`.
- Thread-safe in-memory TTL cache (`MCP_REGISTRY_CACHE_TTL_SECONDS`, default `300s`).

### Scoring Methodology (`backend/app/modules/recommendations/`)
Default configurable weights sum to **100**:

| Factor | Weight | Notes |
| --- | --- | --- |
| Capability relevance | `40.0` | Exact + conservative alias overlap against required capabilities. |
| Integration category relevance | `20.0` | Exact match against project integration categories. |
| Description relevance | `15.0` | Capped supplementary token overlap — never treated as compatibility proof. |
| Technology compatibility | `15.0` | Explicit service/DB/design tech matching (generic UI frameworks excluded). |
| Metadata completeness | `10.0` | Description, version, repository/docs URL, transport, package/remote, status. |

- **Hard relevance gate:** Candidates with zero matched capabilities, zero matched technologies, and zero category score are excluded regardless of metadata completeness.
- **Minimum threshold:** Candidates below `25.0` or marked `"deprecated"` are excluded.

### Key API Endpoints (`/api/v1`)
- **Health & Activity:** `GET /health`, `GET /activity`
- **Projects:** `GET/POST /projects`, `GET/PATCH/DELETE /projects/{project_id}`, `GET /projects/{project_id}/activity`
- **AI Analysis (Phase 4):** `GET /ai/providers`, `GET /ai/models`, `GET /ai/health`, `POST /projects/{project_id}/analyze`, `GET /projects/{project_id}/analyses`
- **MCP Discovery & Recommendations (Phase 5):**
  - `POST /projects/{project_id}/discover` (`live_registry` / `registry_partial` / `catalog_fallback`)
  - `GET /projects/{project_id}/recommendations`
  - `GET /mcp/servers`, `GET /mcp/servers/{server_id}` (and Phase 3 `/mcp-servers` compatibility alias)
- **Integrations & Jobs:** `GET /projects/{project_id}/integrations`, `PUT /projects/{project_id}/integrations/{server_id}`, `PATCH /projects/{project_id}/integrations/{integration_id}`, `GET /jobs`, `GET /jobs/{job_id}`

### Database Migrations (`database/supabase/migrations/`)
Apply in order via Supabase Dashboard SQL Editor or Supabase CLI (`supabase db push`):
1. `0001_initial_schema.sql` — Core 6 tables (`projects`, `mcp_servers`, `installations`, `project_integrations`, `execution_jobs`, `activity_logs`) with RLS enabled.
2. `0002_project_analyses.sql` — Additive `project_analyses` table (RLS enabled).
3. `0003_mcp_discovery_recommendations.sql` — Extends `mcp_servers` with 8 discovery metadata columns + partial unique index on `registry_identifier`, and adds `project_recommendations` (RLS enabled, zero unrestricted public policies).
4. `0004_setup_plans.sql` — Adds `setup_plans` (`UNIQUE (project_id, server_id)`, status/complexity/method checks, `updated_at` trigger, RLS enabled, zero public policies).
5. `0005_local_agents_execution.sql` — Adds `local_agents` (RLS enabled, zero public policies) and extends `execution_jobs` with `setup_plan_id`, `server_id`, `agent_id`, `current_step`, `progress_pct`, `logs`, `error_message`, `started_at`, `completed_at`, and full Phase 7 lifecycle status CHECK constraint.

Optional seed: `database/supabase/seed/0001_mcp_servers_seed.sql`.

### Environment Variables (`backend/.env.example`)
- **Database:** `DATABASE_URL`, `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_CONNECT_TIMEOUT`, `DB_ECHO`, `DB_DISABLE_PREPARED_STATEMENTS`, `DEFAULT_DEVICE_ID`
- **AI Providers:** `AI_DEFAULT_PROVIDER`, `AI_REQUEST_TIMEOUT_SECONDS`, `OLLAMA_BASE_URL`, `OLLAMA_DEFAULT_MODEL`, `OPENAI_API_KEY`, `OPENAI_DEFAULT_MODEL`, `OPENAI_BASE_URL`
- **MCP Registry:** `MCP_REGISTRY_BASE_URL`, `MCP_REGISTRY_TIMEOUT_SECONDS`, `MCP_REGISTRY_CACHE_TTL_SECONDS`, `MCP_REGISTRY_MAX_PAGES`, `MCP_REGISTRY_PAGE_LIMIT`

### Testing & Verification

```powershell
# Backend tests & lint (offline / mocked providers & registry, isolated SQLite)
cd backend
.\.venv\Scripts\pytest.exe -v tests
.\.venv\Scripts\ruff.exe check app tests

# Frontend type-check & production build (Windows PowerShell)
cd ..\frontend
npm.cmd run build
```

### Known Limitations
- Keyword-based capability extraction on raw registry manifests can occasionally infer `source_code_management` when non-Git servers mention GitHub in their description.
- Mounting `mcp_servers.router` under both `/mcp-servers` and `/mcp/servers` logs a harmless FastAPI OpenAPI duplicate-operation-ID warning.
- Live Supabase DB and live LLM execution require configuring `DATABASE_URL` and either Ollama or `OPENAI_API_KEY` in `backend/.env`.
- Local agent execution, installation, credential management, and authentication are deferred to Phase 6+.

## Phase 6: MCP Setup Planning & User Approval

### Workflow

```text
Phase 5 Recommended MCP Servers
   │  User selects servers in Project Workspace
   ▼
SetupMetadataResearcher (verified npm / pypi / docker / remote profiles + official docs)
   │
   ▼
SetupPlanBuilder (prerequisites, runtime deps, env-var NAMES, permissions, security risks)
   │  Secret & shell-injection validation (security.py)
   ▼
Persist in public.setup_plans (RLS enabled, zero secret values)
   │
   ▼
Frontend Review & Approval UI (SetupPlansPanel + SetupPlanDetailModal)
   │  Edit non-secret config · Regenerate · Approve / Reject (with confirmation)
   ▼
Authorized for Phase 7 (NO installation or local execution in Phase 6)
```

### Supported Verified Installation Methods (`backend/app/modules/setup_planning/`)
- `npm` — verified npm package identifier (e.g., `@modelcontextprotocol/server-filesystem`)
- `pypi` — verified Python package identifier
- `docker` — verified official container image (e.g., `ghcr.io/github/github-mcp-server`)
- `remote` — verified `http://` / `https://` remote MCP endpoint (e.g., Figma, Linear, Notion)
- `unknown` — honestly flagged when metadata is insufficient (sets status to `needs_information`)

### Approval Lifecycle
`draft` / `needs_information` → `under_review` (on non-secret config edit) → `approved` (blocked with `409 Conflict` while `needs_information`) or `rejected`.
- Editing an `approved` plan automatically clears `approved_at` and moves it back to `under_review` so stale approvals never survive edits.
- Regenerating rebuilds from latest verified metadata and clears prior approvals.
- Every state change appends an entry to `approval_history` and logs to `activity_logs` without secret values.

### Phase 6 API Endpoints (`/api/v1`)
- `POST /projects/{project_id}/setup-plans` (`201 Created`) — Generate setup plans for selected `server_ids`
- `GET /projects/{project_id}/setup-plans?status=` — List project setup plans
- `GET /setup-plans/{plan_id}` — Retrieve full setup plan
- `PATCH /setup-plans/{plan_id}` — Edit non-secret `user_config` (rejects secrets with `400 secret_value_rejected`)
- `POST /setup-plans/{plan_id}/regenerate` — Rebuild plan from latest verified metadata
- `POST /setup-plans/{plan_id}/approve` — Explicitly approve plan for Phase 7 (no install/execution)
- `POST /setup-plans/{plan_id}/reject` — Reject plan with optional notes

### Security Measures
- Zero shell command execution and zero local filesystem modifications.
- Recursive secret key & secret value rejection (`validate_non_secret_config`) without ever echoing offending values.
- Required environment variables are listed by **name only** with `<ENV_VAR_NAME>` placeholders in `proposed_config`.
- High-risk scopes (`write`, `delete`, `execute`, `shell`, `admin`, `root`, `push`, etc.) are automatically elevated to `risk_level="high"` with `requires_explicit_review=true`.
- External documentation URLs are restricted strictly to `http://` and `https://`.

### Known Limitations (Phase 6)
- `@modelcontextprotocol/server-filesystem`'s static profile note (`"Specify the exact allowed directory paths before Phase 7 execution."`) remains in `missing_information` even after `allowed_directories` is supplied in `user_config`.
- Legacy `@modelcontextprotocol/server-github`, `@modelcontextprotocol/server-postgres`, and `mcp-server-sqlite` profiles reflect their upstream archival/deprecation status and recommend modern alternatives where available.
- Live persistence of setup plans requires applying `0004_setup_plans.sql` in Supabase SQL Editor.

## Phase 7: Local Agent Execution & MCP Installation

### Architecture

```text
React Frontend (ExecutionPanel + ExecutionConfirmModal)
   │  HTTP/JSON  (/api/v1/projects/{id}/execution-jobs, /execution-jobs/{id}, /agents/status)
   ▼
FastAPI Backend (AgentHub + ExecutionService)  ◄──►  Supabase PostgreSQL
   │  Authenticated Outbound WebSocket  (WS /api/v1/agents/ws, header: X-Agent-Token)
   ▼
Python Local Agent (local-agent/)
   ├── JobExecutor (validates approval_status == "approved" before execution)
   ├── Installation Adapters (npm [--ignore-scripts], pypi [isolated .venv], docker [pull only], remote [read-only probe])
   ├── ConfigManager (Claude Desktop, Cursor, VS Code — backup + atomic write + schema check + rollback)
   └── CredentialStore (OS keyring, secret-free JSON configs, outbound log redaction)
```

### Independent Startup Instructions (3 Terminals — Windows PowerShell)

Set a matching shared secret `LOCAL_AGENT_TOKEN` in your untracked root `.env` (or `backend\.env` and `local-agent\.env`) before starting.

1. **Backend (Terminal 1):**
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```
2. **Frontend (Terminal 2):**
   ```powershell
   cd frontend
   npm.cmd run dev
   ```
3. **Local Agent (Terminal 3):**
   ```powershell
   cd local-agent
   .\.venv\Scripts\python.exe -m local_agent.main
   ```

### WebSocket Authentication & Security Controls
- Strictly **outbound** WebSocket initiated by the Local Agent — no inbound execution port is opened on the user's machine.
- Fail-closed `X-Agent-Token` authentication using constant-time `hmac.compare_digest()` (`4401` close before accept if missing/invalid/unconfigured).
- Unapproved setup plans are rejected on **both** the backend (`409 Conflict`) and the Local Agent (`ApprovedJobPayload`).
- All installation adapters use argument arrays with `shell=False`, strict package/image/URL validation, `--ignore-scripts` for npm, isolated `.venv` for PyPI, `docker pull` only (no container execution), SSRF/metadata IP blocking for remote probes, and path-contained rollback.
- Client JSON configs never store plaintext secrets; secrets are checked via OS `keyring` (`universal-mcp-agent` namespace) and redacted recursively before any outbound WebSocket message or DB log write.
- Existing config entries are never silently overwritten unless `overwrite_approved=true`, and timestamped backups are created prior to atomic replacement.

### Phase 7 API Endpoints (`/api/v1`)
- `GET /agents/status` — Live Local Agent connection & capability status
- `WS /agents/ws` — Authenticated outbound Local Agent WebSocket channel
- `POST /projects/{project_id}/execution-jobs` (`201`) — Create/dispatch job for an explicitly approved setup plan
- `GET /projects/{project_id}/execution-jobs` — List execution history for a project
- `GET /execution-jobs/{job_id}` — Retrieve job status, progress, and sanitized logs
- `POST /execution-jobs/{job_id}/cancel` — Cancel queued/active execution
- `POST /execution-jobs/{job_id}/retry` (`201`) — Retry failed/cancelled job (re-verifies plan is still `approved`)

### Execution Lifecycle States
`pending` → `queued` → `agent_connected` → `validating` → `installing` → `configuring` → `verifying` → `completed` (or `requires_user_action`, `failed`, `cancelled`).

### Testing (All Mocked / Isolated)
```powershell
# Backend tests & lint
cd backend
.\.venv\Scripts\pytest.exe -v tests
.\.venv\Scripts\ruff.exe check app tests

# Local Agent tests & lint
cd ..\local-agent
.\.venv\Scripts\pytest.exe -v tests
.\.venv\Scripts\ruff.exe check src tests

# Frontend type-check & production build
cd ..\frontend
npm.cmd run build
```

## Getting Started (Foundation Verification)

### Prerequisites

- Node.js 20+ (and `npm`)
- Python 3.11+ (with `uv` or `pip`)

### Backend

```bash
cd backend
cp .env.example .env
# Using uv:
uv venv
uv pip install -e ".[dev]"
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Health check: `GET http://127.0.0.1:8000/api/v1/health`

### Frontend

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Runs at `http://localhost:5173`.

### Local Agent

```bash
cd local-agent
cp .env.example .env
uv venv
uv pip install -e ".[dev]"
```

(The local agent entrypoint is scaffolded only; runtime server and execution handlers will be implemented in later phases.)

## Environment & Security

- Copy `.env.example` to `.env` inside each service as needed.
- Never commit `.env` files, API keys, service role keys, or local client secrets.
- Authentication is intentionally excluded from Version 1.

## Documentation

- [Architecture Overview](docs/architecture/overview.md) — System diagram, 3-app boundaries, Phase 1–7 flow, and security model.
- [API Reference](docs/api/endpoints.md) — `/api/v1` REST endpoints and `WS /api/v1/agents/ws` protocol messages.
- [Getting Started](docs/guides/getting-started.md) — Environment variables, migrations `0001`–`0005`, 3-terminal startup, tests, and troubleshooting.
- [Vercel Deployment](docs/guides/vercel-deployment.md) — Deploy the Vite frontend to Vercel, configure `VITE_API_BASE_URL` and backend CORS, and understand backend/Local Agent hosting boundaries.
