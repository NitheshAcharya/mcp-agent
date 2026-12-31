# Universal MCP Agent

An intelligent platform for analyzing user requirements, discovering relevant Model Context Protocol (MCP) servers, recommending optimal tool combinations, generating setup plans, and safely managing MCP client configurations on a user's machine.

> **Status:** Phase 5 Complete — Repository foundation, React dashboard, Supabase PostgreSQL integration, AI Requirement Analysis (Ollama & OpenAI), and MCP Registry Discovery & Recommendation Engine are implemented. MCP installation, local-agent execution, credential management, and authentication remain deferred to Phase 6+.

## Architecture Overview

The repository is organized as three decoupled applications backed by Supabase PostgreSQL:

```text
Frontend (React + Vite)
   │  HTTP / REST (JSON)
   ▼
Backend (Python + FastAPI)  ◄────►  Supabase PostgreSQL
   │  Local HTTP / WebSocket (JSON)
   ▼
Local Agent (Python)
   └── Local MCP client detection, config backup/updates, approved setup execution
```

### Applications

| Directory | Stack | Responsibility |
| --- | --- | --- |
| `frontend/` | React, Vite, TypeScript | User interface for submitting prompts, inspecting recommendations, reviewing setup plans, and tracking client configuration state. |
| `backend/` | Python, FastAPI | Core API and modular domain layer for AI, prompt analysis, MCP discovery, recommendations, setup planning, config management policies, and MCP client metadata. |
| `local-agent/` | Python | Lightweight local companion running on the user's machine to detect installed MCP clients, manage local configuration files safely, and execute approved setup plans. |
| `database/` | Supabase PostgreSQL | Database configuration, SQL migrations, schema definitions, and seed data for MCP catalogs, analyses, plans, and configuration history. |
| `docs/` | Markdown | Architecture decision records, API specifications, and developer guides. |
| `tests/` | pytest / E2E | Cross-service integration and end-to-end test suites. |

### Backend Modular Layout

Domain capabilities live under `backend/app/modules/`:

- `ai/` — Model provider abstraction and LLM orchestration.
- `prompt_analysis/` — Parsing user intent, workflows, and required tool capabilities.
- `mcp_discovery/` — Searching and normalizing MCP server registries and metadata.
- `recommendations/` — Ranking and matching MCP servers to analyzed requirements.
- `setup_planning/` — Producing structured, reviewable installation and configuration plans.
- `config_management/` — Configuration schemas, validation rules, and diff/state tracking.
- `mcp_client_management/` — Definitions and metadata for supported MCP clients (e.g., IDEs, desktop clients, CLIs).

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
