# API Reference (`/api/v1`)

All REST endpoints are mounted under `API_V1_PREFIX` (default `/api/v1`). Interactive OpenAPI docs are served by FastAPI at `/docs` when the backend is running.

## Health & Activity

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Service metadata and PostgreSQL connectivity status (`connected`, `not_configured`, or `unavailable`). Returns `ok` or `degraded`. |
| `GET` | `/api/v1/activity` | List global activity logs. Query: `project_id`, `limit` (`1..200`, default `50`), `offset` (`>=0`). |

## Projects

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/projects` | `200` | List projects. Query: `status`, `project_type`, `limit` (`1..200`), `offset`. |
| `POST` | `/api/v1/projects` | `201` | Create a new project workspace. |
| `GET` | `/api/v1/projects/{project_id}` | `200` | Retrieve a single project. |
| `PATCH` | `/api/v1/projects/{project_id}` | `200` | Update project metadata, prompt, goal, or status. |
| `DELETE` | `/api/v1/projects/{project_id}` | `204` | Delete a project. |
| `GET` | `/api/v1/projects/{project_id}/activity` | `200` | List activity logs scoped to a project (`404` if missing). Query: `limit`, `offset`. |

## AI Providers & Requirement Analysis (Phase 4)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/ai/providers` | `200` | List configured AI providers (`ollama`, `openai`) and status. |
| `GET` | `/api/v1/ai/models` | `200` | List available models. Query: optional `provider`. |
| `GET` | `/api/v1/ai/health` | `200` | Health summary for AI providers. |
| `POST` | `/api/v1/projects/{project_id}/analyze` | `201` | Run AI requirement analysis and persist a `project_analyses` record. |
| `GET` | `/api/v1/projects/{project_id}/analyses` | `200` | List stored analyses for a project. Query: `limit` (`1..100`, default `20`), `offset`. |

## MCP Discovery, Recommendations & Catalog (Phase 5)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/projects/{project_id}/discover` | `200` | Discover from official MCP Registry (with catalog fallback) and persist ranked recommendations. Optional body `DiscoverProjectRequest`. |
| `GET` | `/api/v1/projects/{project_id}/recommendations` | `200` | Fetch persisted ranked recommendations for a project. |
| `GET` | `/api/v1/mcp/servers` | `200` | List catalog MCP servers (read-only). Query: `category`, `verified_status`, `search`, `limit` (`1..200`), `offset`. |
| `GET` | `/api/v1/mcp/servers/{server_id}` | `200` | Retrieve a single MCP server record. |

> Compatibility alias: `/api/v1/mcp-servers` exposes the same read-only routes as `/api/v1/mcp/servers` with `include_in_schema=False`.

## Project Integrations

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/projects/{project_id}/integrations` | `200` | List integrations attached to a project. |
| `PUT` | `/api/v1/projects/{project_id}/integrations/{server_id}` | `200` | Upsert/enable a server integration for a project. |
| `PATCH` | `/api/v1/projects/{project_id}/integrations/{integration_id}` | `200` | Update an existing integration's enabled state, permissions, or config status. |

## Setup Plans & Approval (Phase 6)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/projects/{project_id}/setup-plans` | `201` | Generate setup plans for selected `server_ids`. |
| `GET` | `/api/v1/projects/{project_id}/setup-plans` | `200` | List project setup plans. Query: optional `status`. |
| `GET` | `/api/v1/setup-plans/{plan_id}` | `200` | Retrieve a full setup plan. |
| `PATCH` | `/api/v1/setup-plans/{plan_id}` | `200` | Edit non-secret `user_config`. Rejects secret keys/values (`400`); clears prior approval. |
| `POST` | `/api/v1/setup-plans/{plan_id}/regenerate` | `200` | Rebuild plan from latest verified metadata and clear prior approval. |
| `POST` | `/api/v1/setup-plans/{plan_id}/approve` | `200` | Explicitly approve plan for Phase 7 execution (`409` if `needs_information`). |
| `POST` | `/api/v1/setup-plans/{plan_id}/reject` | `200` | Reject plan with optional decision notes. |

## Local Agents & Execution Jobs (Phase 7)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/agents/status` | `200` | Return auth configuration flag, live `connected_count`, and persisted agents merged with WebSocket state. |
| `WS` | `/api/v1/agents/ws` | — | Authenticated outbound WebSocket channel for Local Agents (see protocol below). |
| `POST` | `/api/v1/projects/{project_id}/execution-jobs` | `201` | Queue and (if an agent is connected) dispatch a job for an `approved` setup plan (`409` otherwise). |
| `GET` | `/api/v1/projects/{project_id}/execution-jobs` | `200` | List execution jobs for a project. Query: `status`, `limit` (`1..200`, default `50`), `offset`. |
| `GET` | `/api/v1/execution-jobs/{job_id}` | `200` | Retrieve execution job status, progress, result metadata, and sanitized logs. |
| `POST` | `/api/v1/execution-jobs/{job_id}/cancel` | `200` | Cancel a queued or active job and notify the owning agent. |
| `POST` | `/api/v1/execution-jobs/{job_id}/retry` | `201` | Retry a failed or cancelled job (re-verifies the linked setup plan is still `approved`). |
| `GET` | `/api/v1/jobs` | `200` | Global read-only job listing (Phase 3). Query: `project_id`, `status`, `limit` (`1..200`), `offset`. |
| `GET` | `/api/v1/jobs/{job_id}` | `200` | Read-only job lookup by ID. |

## WebSocket Protocol (`WS /api/v1/agents/ws`)

- **Authentication:** Required HTTP header `X-Agent-Token` matching backend `LOCAL_AGENT_TOKEN` via constant-time `hmac.compare_digest()`. Missing, invalid, or unconfigured tokens are closed immediately with code `4401` before `accept()`.
- **Payload format:** UTF-8 JSON objects with a `type` discriminator. Non-JSON / non-object frames are ignored.

### Agent → Backend Messages

| `type` | Key Fields | Behavior |
| --- | --- | --- |
| `register` | `agent_id` (required), `agent_name`/`name`, `agent_version`, `os_info` (str or dict), `capabilities` (obj) | Registers the socket in `AgentHub`, upserts `public.local_agents` as `online`, and replies with `registered`. |
| `heartbeat` | *(must be registered)* | Updates `last_heartbeat_at` and replies with `heartbeat_ack`. |
| `job_update` | `job_id`, `status`, `step`/`stage`, `progress` (`0..100`), `message`, `error`, `timestamp`, plus optional result fields (`installation_result`, `config_status`, `installed_version`, `installation_method`, `target`, `install_path`, `config_path`, `backup_path`, `requires_user_action`, `user_action_reasons`, `rollback_message`, `details`) | Verifies owning `agent_id`, ignores terminal jobs, redacts secrets, and updates `public.execution_jobs`. |
| `job_cancel_ack` | `job_id` | Marks owned non-terminal job as `cancelled` with an audit log entry. |

### Backend → Agent Messages

| `type` | Key Fields | Behavior |
| --- | --- | --- |
| `registered` | `agent_id`, `heartbeat_interval_seconds`, `timestamp` | Confirms successful registration and heartbeat cadence. |
| `heartbeat_ack` | `agent_id`, `timestamp` | Acknowledges agent heartbeat. |
| `execute_job` | `job_id`, `project_id`, `setup_plan_id`, `server_id`, `server_name`, `approval_status` (`"approved"`), `approved_at`, `plan_data`, `user_config`, `target_client`, `overwrite_approved` | Dispatches an approved installation job (raw secret values stripped). |
| `cancel_job` | `job_id`, `timestamp` | Requests cancellation of an active job on the agent. |

### Execution Job Status Lifecycle

`pending` → `queued` → `agent_connected` → `validating` → `installing` → `configuring` → `verifying` → `completed` (or `requires_user_action`, `failed`, `cancelled`; legacy aliases `running`, `succeeded` remain valid in DB constraints).
