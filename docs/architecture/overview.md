# Architecture Overview

Universal MCP Agent is a three-application platform backed by Supabase PostgreSQL. It covers **Phases 1–7**: project workspace persistence, AI requirement analysis, official MCP Registry discovery and ranked recommendations, reviewable setup planning with explicit human approval, and authenticated outbound Local Agent execution.

> Multi-user authentication and automatic MCP tool invocation are out of scope for Version 1 (deferred to Phase 8+).

## System Diagram

```mermaid
flowchart LR
    FE["Frontend (React + Vite + TS)<br/>localhost:5173"]
    BE["Backend (FastAPI + SQLAlchemy)<br/>127.0.0.1:8000/api/v1"]
    DB["Supabase PostgreSQL<br/>(RLS enabled, no public policies)"]
    EXT_AI["AI Providers<br/>(Ollama local / OpenAI cloud)"]
    EXT_REG["Official MCP Registry<br/>registry.modelcontextprotocol.io"]
    LA["Local Agent (Python)<br/>~/.universal-mcp-agent"]
    CLIENTS["Local MCP Clients<br/>(VS Code, Cursor, Claude Desktop)"]

    FE -- "HTTP / REST (JSON)" --> BE
    BE -- "psycopg / SQL" --> DB
    BE -- "HTTP" --> EXT_AI
    BE -- "HTTP (TTL cached)" --> EXT_REG
    LA -- "Outbound WSS/WS (X-Agent-Token)" --> BE
    LA -- "Backup + atomic JSON write" --> CLIENTS
```

## Application Boundaries

| App / Directory | Stack | Responsibilities | Boundaries |
| --- | --- | --- | --- |
| `frontend/` | React 19, Vite 6, TypeScript 5 | Dashboard, Project Workspace, MCP Discover catalog, Integrations manager, Settings UI, and execution status/approval controls. | Never holds API keys, database URLs, or `LOCAL_AGENT_TOKEN`. Only talks to Backend REST endpoints. |
| `backend/` | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy | REST API (`/api/v1`), AI analysis (`app/ai/`), domain modules (`app/modules/`), persistence repositories, approval enforcement, log redaction, and `AgentHub` WebSocket broker. | Never executes shell commands or modifies local MCP client files directly. |
| `local-agent/` | Python 3.11+, WebSockets, OS keyring | Connects outbound to `/api/v1/agents/ws`, validates approved payloads, runs isolated install adapters (`npm`, `pypi`, `docker pull`, `remote` probe), manages client config backups/atomic writes/rollbacks. | Opens **no** inbound listening port. Rejects unapproved jobs locally even if dispatched. |
| `database/` | Supabase PostgreSQL 15+ | Versioned SQL migrations (`0001`–`0005`) and optional catalog seed (`0001_mcp_servers_seed.sql`). | Infrastructure store only in V1; stores metadata and redacted logs — never plaintext secrets. |

## Phase 1–7 End-to-End Flow

1. **Foundation & Workspace (Phases 1–3):** User creates/manages projects and browses/toggles catalog MCP servers persisted in PostgreSQL (`projects`, `mcp_servers`, `installations`, `project_integrations`, `execution_jobs`, `activity_logs`).
2. **AI Requirement Analysis (Phase 4):** Backend sends the project prompt/goal to Ollama or OpenAI and persists structured capabilities, technologies, and integration categories in `project_analyses`.
3. **Discovery & Recommendations (Phase 5):** `MCPRegistryClient` queries the official MCP Registry (`GET /v0.1/servers`) with TTL caching, URL validation, and deduplication, upserts into `mcp_servers`, and `RecommendationEngine` persists ranked results in `project_recommendations` (hard relevance gate + weighted 0–100 score, excluding deprecated or `< 25.0` entries).
4. **Setup Planning & Approval (Phase 6):** `SetupPlanBuilder` generates `setup_plans` (`npm`, `pypi`, `docker`, `remote`, or `unknown` → `needs_information`). Users edit non-secret config, regenerate, reject, or explicitly **approve**. Any edit/regeneration clears prior approval.
5. **Local Agent Execution (Phase 7):** For an `approved` plan only, Backend creates an `execution_jobs` row and dispatches `execute_job` over the authenticated outbound WebSocket to a connected `local_agents` worker. The agent runs `validating → installing → configuring → verifying → completed` (or `requires_user_action` / `failed` / `cancelled`) and streams redacted `job_update` events back.

## Security Model

- **Database RLS:** Every table created by migrations `0001`–`0005` enables PostgreSQL Row Level Security (`ENABLE ROW LEVEL SECURITY`) with zero unrestricted public/anon policies so Supabase PostgREST public access is denied by default.
- **Secret Exclusion & Redaction:**
  - Frontend never collects, stores, or renders secrets.
  - Setup plans reject secret keys/values recursively (`validate_non_secret_config`) and represent required env vars by **name only** (`<ENV_VAR_NAME>`).
  - Outbound `execute_job` payloads strip raw secret values (`_strip_secret_keys_for_dispatch`).
  - `execution_service.redact_text()` and Local Agent redaction scrub URLs with credentials, Bearer tokens, JWTs, API keys, and `*_TOKEN`/`*_SECRET`/`*_PASSWORD`/`*_API_KEY` assignments before persisting logs or emitting WebSocket messages.
  - Client JSON configs never store plaintext secrets; OS `keyring` (`universal-mcp-agent`) is used for secret checks.
- **Outbound Authenticated WebSocket:**
  - Connection is initiated strictly outbound by `local-agent/` to `WS /api/v1/agents/ws`.
  - Fail-closed `X-Agent-Token` check using constant-time `hmac.compare_digest()`; missing, invalid, or unconfigured tokens are closed with WebSocket code `4401` before accept.
  - `job_update` ownership checks prevent one agent from updating another agent's job, and terminal states (`completed`, `failed`, `cancelled`, `succeeded`) are immutable.
- **Safe Local Execution:**
  - Dual approval enforcement: Backend returns `409 Conflict` for unapproved plans; Local Agent validates `approval_status == "approved"`.
  - Installers use argv lists (`shell=False`), `--ignore-scripts` for npm, isolated `.venv` for PyPI, `docker pull` only (no container run), and SSRF/metadata IP blocking for remote probes.
  - Existing client config entries are backed up prior to atomic replacement and never silently overwritten unless `overwrite_approved=true`.
