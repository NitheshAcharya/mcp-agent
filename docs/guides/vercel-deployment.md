# Deploying the Frontend to Vercel

This project deploys the **React + Vite frontend** to Vercel. The FastAPI backend (with its WebSocket channel) and the Python Local Agent run on separate hosts/machines.

> **Why only the frontend?** The Local Agent connects outbound to the backend through a persistent WebSocket (`/api/v1/agents/ws`) and executes approved plans on the user's machine. Vercel Functions do not support this long-lived WebSocket execution model. Host the backend on a service that supports Python ASGI + WebSockets (Render, Railway, Fly.io, a VPS, etc.).

## What is already configured

Added to the repository for Vercel compatibility:

| File | Purpose |
| --- | --- |
| `vercel.json` (repo root) | Builds `frontend/` from the monorepo root, outputs `frontend/dist`, applies SPA fallback, asset caching, and security headers. |
| `frontend/vercel.json` | Same configuration for projects whose Vercel **Root Directory** is set to `frontend`. |
| `.vercelignore` | Keeps backend, local agent, database SQL, docs, and tests out of the frontend deployment upload. |
| `frontend/package.json` | Declares `"engines": { "node": ">=20" }`. |
| `frontend/.env.example` | Documents `VITE_API_BASE_URL` including a production example. |

The app uses hash-based routes (`#/dashboard`, `#/discover`, …), so no server rewrite is required for routing. The included `rewrites` rule points any unknown non-asset path to `index.html`.

## 1. Prerequisites

- A Vercel account with this Git repository connected.
- A deployed FastAPI backend reachable over HTTPS, e.g. `https://api.yourdomain.com`.
- Backend `DATABASE_URL` (Supabase PostgreSQL) configured and migrations `0001`–`0005` applied.
- A custom domain is optional.

## 2. Environment Variables (Vercel Project Settings)

Set these for **Production** (and **Preview** if you want preview deployments to work):

| Variable | Example | Notes |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `https://api.yourdomain.com/api/v1` | Must include `/api/v1` and must **not** end with a slash. This value is embedded in the browser bundle — never put secrets in `VITE_*` variables. |

To support local development alongside production, keep different values per Vercel environment:

- **Production:** `https://api.yourdomain.com/api/v1`
- **Preview:** your staging backend URL, or the same backend if CORS allows the preview origin.

### Required Backend Environment Variables (Render / Railway / Fly.io)

Configure these on your deployed FastAPI backend (never in Vercel):

```env
APP_ENV=production
AI_DEFAULT_PROVIDER=gemini
GEMINI_API_KEY=...
GEMINI_DEFAULT_MODEL=gemini-2.5-flash
DATABASE_URL=...
CORS_ORIGIN_REGEX=https://([a-zA-Z0-9-]+\.)*vercel\.app
```

> **Important Security & Architecture Rules:**
> - **Ollama (`http://127.0.0.1:11434`) is for local development only** — it only works when the backend and Ollama run on the same local machine.
> - **Vercel frontend cannot directly access your local Ollama.**
> - **API keys must only exist in the backend environment** (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY`, `DATABASE_URL`). The frontend (`VITE_*`) must never contain AI provider secrets.

## 3. Deploy

### Option A — Vercel Dashboard (recommended)

1. Push the repository to GitHub/GitLab/Bitbucket and import it in Vercel.
2. Set **Root Directory** to `frontend` (uses `frontend/vercel.json`).
   - Alternatively leave Root Directory empty to use the root `vercel.json`, which builds `frontend/` via `cd frontend && npm ci` / `npm run build`.
3. Framework Preset: **Vite** (already pinned in both `vercel.json` files).
4. Build Command: `npm run build`
5. Output Directory: `dist`
6. Add `VITE_API_BASE_URL` under **Settings → Environment Variables**.
7. Click **Deploy**.

### Option B — Vercel CLI

```powershell
# From the repo root (uses root vercel.json)
npx vercel

# Or from the frontend directory (uses frontend/vercel.json)
cd frontend
npx vercel
```

For production:

```powershell
npx vercel --prod
```

Set the environment variable first if using the CLI:

```powershell
npx vercel env add VITE_API_BASE_URL production
```

## 4. Backend CORS Configuration

The backend accepts browser requests from origins listed in `CORS_ORIGINS`, plus Vercel production and preview origins by default via `CORS_ORIGIN_REGEX` (`https://([a-zA-Z0-9-]+\.)*vercel\.app`). To restrict access to explicit origins only, set `CORS_ORIGIN_REGEX=` (empty). You can also list your Vercel domain explicitly in `CORS_ORIGINS`:

```env
CORS_ORIGINS=https://your-app.vercel.app,https://your-custom-domain.com,http://localhost:5173,http://127.0.0.1:5173
```

Notes:

- Origins must include the scheme and must not end with a trailing slash.
- Vercel **Preview** deployments use generated URLs such as `https://your-app-git-branch-team.vercel.app`. Each unique preview URL must be added to `CORS_ORIGINS`, or use the production alias/custom domain for preview testing. A stable preview alias or custom domain avoids repeated CORS updates.
- If your frontend and backend share a custom domain via a reverse proxy (e.g. `app.yourdomain.com` + `api.yourdomain.com`), add both origins as needed.

## 5. Local Agent (Unchanged)

The Local Agent still runs on the user's machine and connects to the deployed backend over its outbound WebSocket using `BACKEND_API_URL` / `BACKEND_WS_URL`:

```powershell
cd local-agent
.\.venv\Scripts\python.exe -m local_agent.main
```

Set `BACKEND_API_URL=https://api.yourdomain.com/api/v1` (and `LOCAL_AGENT_TOKEN` matching the backend) in the environment where the Local Agent runs. Execution cannot run inside Vercel serverless functions.

## 6. Verification Checklist

1. Open `https://your-app.vercel.app` — dark dashboard loads.
2. Check DevTools → Network: requests go to `https://api.yourdomain.com/api/v1/...` (not `127.0.0.1:8000`).
3. Confirm the top banner shows **Connected to FastAPI & PostgreSQL** rather than **Backend Unreachable**.
4. Run through Dashboard, MCP Discover, Project Workspace, Setup Plans, Execution Monitor, Visual Orchestration, Integrations, and Settings.
5. If execution is required, start the Local Agent pointed at the deployed backend and confirm it appears online in Integrations / Execution Monitor.

## 7. Troubleshooting

| Symptom | Cause / Fix |
| --- | --- |
| Banner shows **Backend Unreachable** at `http://127.0.0.1:8000` | `VITE_API_BASE_URL` was not set at build time. Add it in Vercel env settings, then **redeploy** (Vite embeds `VITE_*` values during the build). |
| Browser console shows a CORS error | Add the exact Vercel origin (including preview URL if applicable) to backend `CORS_ORIGINS` and restart the backend. |
| Banner shows **Database Not Configured** | Backend environment is missing `DATABASE_URL` or cannot reach PostgreSQL. Fix on the backend host, not in Vercel. |
| 404 on direct path such as `/dashboard` | The app uses hash routes (`/#/dashboard`). The included SPA rewrite covers non-hash paths; verify `vercel.json` was applied. |
| Build fails on `tsc -b` | Run `npm.cmd run build` locally in `frontend/` and fix type errors before deploying; the Vercel build uses the same script. |
| Vercel build fails installing dependencies | Ensure `frontend/package-lock.json` is committed. Both configs use `npm ci`. |
| Local Agent never shows online | The agent cannot connect to Vercel Functions. Point `BACKEND_API_URL` at the exact same backend the frontend uses (the Render URL, not localhost), ensure `LOCAL_AGENT_TOKEN` matches on both sides, and restart the Local Agent. A Local Agent connected to `127.0.0.1:8000` will not appear online in a Vercel frontend connected to Render. |
