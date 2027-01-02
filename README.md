<div align="center">

# Universal MCP Agent

### Turn a plain-English goal into a ready-to-use MCP workspace.

<p>
  <a href="https://mcp-agent-five.vercel.app/"><strong>Open Live Demo</strong></a>
  ·
  <a href="docs/guides/getting-started.md">Get Started</a>
  ·
  <a href="docs/architecture/overview.md">Architecture</a>
</p>

![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=20232a&style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white&style=flat-square)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white&style=flat-square)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white&style=flat-square)
![Status](https://img.shields.io/badge/status-prototype-orange?style=flat-square)

</div>

> **Prototype status:** The Vercel frontend is available, but the production backend, database, AI provider, and Local Agent must be configured separately for the full workflow to run.

An intelligent, beginner-friendly platform that turns plain-English goals into **AI requirement analysis**, **MCP server recommendations**, **reviewable Setup Plans**, **safe Local Agent installation**, and **AI Agent orchestration**.

- **Live Deployment:** [https://mcp-agent-five.vercel.app/](https://mcp-agent-five.vercel.app/)
- **Demo Video:** [Watch Prototype Walkthrough (MP4)](docs/demo/prototype-demo.mp4)

---

## Contents

- [What it does](#what-it-does)
- [How it works](#how-it-works)
- [Features](#feature-by-feature-guide)
- [Architecture](#architecture-overview)
- [Run locally](#running-locally)
- [AI providers](#tech-stack)
- [Security](#architecture-overview)
- [Testing](#automated-tests--verification)
- [Deployment](#deployment--screenshots)

## What it does

Universal MCP Agent helps a beginner go from:

> “I want to build a website from my Figma design and manage the code in GitHub.”

to a reviewed, configurable workspace with the MCP integrations needed to do the work.

It analyzes the goal, recommends MCP servers, creates a setup plan, and—after explicit approval—can use a local companion to install and configure them.

## How it works

```text
Describe your goal
        ↓
AI requirement analysis
        ↓
MCP discovery and recommendations
        ↓
Review a setup plan
        ↓
Approve the changes
        ↓
Local Agent installs and verifies MCPs
        ↓
Work with the connected AI Agent
```

## Problem Statement

Modern AI coding assistants and agents rely on **Model Context Protocol (MCP)** servers to connect to external tools like Figma, GitHub, Slack, Notion, and PostgreSQL. However, setting up MCPs manually is difficult—especially for beginners and vibecoders:

- It is hard to know **which MCP servers** you need for a given goal.
- Installing packages (`npm`, `PyPI`, `Docker`) or configuring remote OAuth/HTTP endpoints requires technical setup.
- Editing IDE config files (VS Code, Cursor, Claude Desktop) by hand is error-prone and risks breaking existing configurations.
- Managing API keys and permissions safely without exposing secrets is confusing.

## Our Approach

**Universal MCP Agent** acts as an end-to-end control plane and guided assistant:

1. **Describe your goal in plain English** (e.g., *"Build a React website from my Figma design and manage the code in GitHub"*).
2. **AI Requirement Analysis** extracts required capabilities, technologies, and potential missing information.
3. **MCP Discovery & Ranking** matches your requirements against the MCP catalog and official MCP Registry.
4. **Setup Plans (Safety Checkpoints)** generate a transparent, human-reviewable plan listing what will be installed, required environment variables, and requested permissions—before anything touches your machine.
5. **Local Companion Agent** safely installs approved MCPs, stores secrets in your local OS keyring, backs up existing IDE configs, and verifies connectivity.
6. **AI Agent Workspace** plans and executes multi-step MCP tool workflows with human-in-the-loop approval for sensitive actions.

---

## Tech Stack

| Layer | Technology | Responsibility |
| --- | --- | --- |
| **Frontend** | React 19, TypeScript, Vite | Interactive web UI for Guided Setup, Dashboard, AI Agent, Project Workspace, MCP Discover, Setup Plans, Execution Monitor, Integrations, Activity, and Settings. |
| **Backend** | Python, FastAPI, SQLAlchemy, Pydantic | REST API, AI provider orchestration, requirement analysis, MCP registry discovery, recommendation scoring, setup planning, and execution job tracking. |
| **Database** | PostgreSQL (Supabase) | Persists projects, analyses, MCP server catalog, recommendations, setup plans, execution jobs, and activity logs. |
| **Local Agent** | Python (WebSocket + OS Keyring) | Lightweight local companion running on your machine to detect MCP clients, back up/update config files, store secrets locally, and execute approved plans. |
| **AI Providers** | Google Gemini (`gemini-2.5-flash`), Groq (`llama-3.3-70b-versatile`), OpenAI (`gpt-4o-mini`), Ollama (local dev) | Structured JSON requirement analysis, task planning, and summarization. |

---

## Architecture Overview

```text
Frontend (React + Vite)
   │  HTTPS / REST (JSON via VITE_API_BASE_URL)
   ▼
Backend (Python + FastAPI)  ◄────►  PostgreSQL (Supabase)
   │  Outbound WebSocket (JSON + Token Auth)
   ▼
Local Agent (Python on user's machine)
   └── OS Keyring secrets, IDE config backups, approved MCP installation & tool execution
```

> **Security Principle:** AI provider API keys (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY`) and `DATABASE_URL` live strictly on the backend environment. The frontend never stores or exposes provider secrets.

---

## Feature-by-Feature Guide

### 1. Dashboard

The Dashboard is the starting point.

Use it to:

- Enter a natural-language request (**Describe what you want to build**).
- Create a new project.
- Check backend, database, AI, MCP catalog, and Local Agent status.
- See recent projects and execution activity.

Example prompt:

> I want to build a website from my Figma design and manage the source code in GitHub.

The system saves this as a project goal and opens the project workspace.

### 2. Guided Setup

Guided Setup is the easiest beginner workflow.

Use it when you do not know which MCPs you need.

You provide a goal such as:

> I want to analyse GitHub repositories and send summaries to Slack.

The system will:

1. Analyze the request.
2. Identify required capabilities.
3. Recommend MCP servers.
4. Create setup plans.
5. Let you review and approve the setup before installation.

### 3. AI Agent

The AI Agent area is for executing AI tasks after your integrations are connected.

It helps with tasks such as:

- Analyzing a project
- Selecting eligible connected tools
- Planning multi-step orchestration with human security review
- Running approved steps and summarizing results from MCP tools

This is where you prompt the agent once your workspace integrations are ready.

### 4. Project Workspace

The Project Workspace is the detailed control center for one project (available under **Advanced**).

It contains several stages:

- **Project:** Stores project name, description, development goal, and project status.
- **Requirement Analysis:** The AI reads your prompt and extracts required capabilities, technologies, integration categories, complexity, missing information, and potential risks (e.g., a Figma website request may extract design file access, design token access, component inspection, source-code management, and React/Next.js compatibility).
- **Recommendations:** Shows MCP servers that match your project, including why each was recommended, capabilities, installation method, risk level, compatibility score, and documentation.
- **Setup Plans:** Creates a reviewable installation/configuration plan for selected MCPs.
- **Execution:** Sends approved setup plans to the Local Agent for installation and configuration.

### 5. MCP Discover

MCP Discover is the MCP catalog browser.

Use it when you want to manually search for MCP servers instead of relying on AI recommendations:

- Browse MCP servers across categories
- Search by name or capability
- Inspect descriptions and installation methods
- Check whether a server matches your active project

For beginners, use **Guided Setup** first. **MCP Discover** is most useful when you already know which integration you want.

### 6. Integrations

Integrations shows which MCP servers are connected to a project.

Use it to:

- Enable or disable MCP integrations
- Run connection health checks and inspect discovered tools
- Manage project-specific credential references
- See whether an integration is ready

Example integrations include Figma, GitHub, Slack, Notion, PostgreSQL, and Linear.

### 7. Setup Plans

Setup Plans are safety checkpoints before installation.

The system does not immediately install packages or edit local files. Instead, it creates a plan that you review:

```text
Plan Created
   ↓
Requirements Review
   ↓
Permission Review
   ↓
Approval
   ↓
Local Agent Execution
```

Use Setup Plans to verify in plain English:

- What will be installed
- Where it will be installed
- What permissions are requested (with clear **Sensitive Permission** warnings)
- Which environment variables or inputs are required
- What happens after approval

### 8. Execution Monitor

Execution Monitor tracks approved installation jobs.

It shows live job stages:

```text
Pending → Queued → Installing → Configuring → Verifying → Completed / Failed / Cancelled / Requires user action
```

Use it to see:

- Progress percentage and current step
- Sanitised execution logs
- Clear error messages
- Retry and Cancel actions

### 9. Local Agent

The Local Agent is a lightweight companion program that runs on your computer.

It is responsible for:

- Installing MCP packages (`npm`, `PyPI`, `Docker`) or validating remote MCP endpoints
- Storing secrets safely in your local OS keyring
- Updating local MCP configuration files for VS Code, Cursor, or Claude Desktop
- Creating configuration backups before editing
- Verifying the setup and reporting progress to the backend

You can connect it in one click from the Dashboard's **Local Agent** card by clicking **Generate Pairing Command**—which creates a temporary 5-minute pairing code (`PAIR-XXXXXX`) and a ready-to-run `uvx` command (no repo cloning or manual token setup required).

The Local Agent is required for local installation and configuration, and is optional when only running cloud-based AI requirement analysis.

### 10. Activity

Activity is the audit history page.

It records events such as:

- Project creation
- Requirement analysis
- MCP recommendations
- Integration changes
- Setup plan approvals
- Installation jobs and execution outcomes

### 11. Settings

Settings controls application preferences and AI connectivity diagnostics:

- Appearance (`Light`, `Dark`, `System`) and compact interface density
- Confirmation prompts and banner visibility
- AI provider and model selection
- **Test AI connection** button to verify live backend AI provider connectivity and surface actionable setup hints
- Backend & Database health visibility

> **Note:** AI provider API keys are configured strictly in backend environment variables, never inside the browser frontend.

### 12. System Pulse

System Pulse is the health summary card on the Dashboard.

It checks:

- FastAPI backend connectivity
- PostgreSQL database status
- Local Agent status
- MCP catalog count

Beginners do not need to manage these individually—they serve as clear diagnostic indicators.

---

## Recommended Beginner Workflow

Use the application in this order:

```text
Dashboard
   ↓
Guided Setup
   ↓
Requirement Analysis
   ↓
Recommendations
   ↓
Integrations
   ↓
Setup Plan
   ↓
Approve
   ↓
Execution Monitor
```

### Example: Building a Website from Figma + GitHub

1. Open **Guided Setup**.
2. Enter: *"Build a React website from my Figma design and manage the code in GitHub."*
3. Review the AI requirement analysis.
4. Confirm the Figma MCP recommendation (and optionally add GitHub MCP).
5. Review the generated Setup Plan and permissions.
6. Approve the plan.
7. Start execution in **Execution Monitor** and wait for the **Local Agent** to configure the tools.
8. Open **AI Agent** and prompt:

> Inspect the Figma design and create the homepage component structure.

---

## Running Locally

### 1. Prerequisites

- **Python 3.11+**
- **Node.js 20+** and `npm`
- **PostgreSQL** (or a Supabase PostgreSQL connection string)
- At least one AI provider key (`GEMINI_API_KEY`, `GROQ_API_KEY`, or `OPENAI_API_KEY`) — or local **Ollama** for offline development

### 2. Backend Setup (`backend/`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Create a `.env` file in the repository root (see `.env.example`):

```env
APP_ENV=development
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/postgres
AI_DEFAULT_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_key_here
GEMINI_DEFAULT_MODEL=gemini-2.5-flash
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
LOCAL_AGENT_TOKEN=your_shared_local_agent_secret
```

Start the backend API:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 3. Frontend Setup (`frontend/`)

```powershell
cd frontend
npm install
```

Create `frontend/.env` (see `frontend/.env.example`):

```env
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
```

Start the development server:

```powershell
npm run dev
```

### 4. Local Companion Agent Setup (`local-agent/`)

Required only when installing/configuring MCP servers locally on your machine:

**Option A — One-Click Pairing Command (No Manual Token Setup):**
Click **Generate Pairing Command** on the Dashboard's **Local Agent** card and run the generated `uvx` command (exchanges a 5-minute one-time code for a per-device token stored in your OS keyring):

```powershell
uvx --from "git+https://github.com/NitheshAcharya/mcp-agent.git#subdirectory=local-agent" universal-mcp-local-agent --pair PAIR-XXXXXX --url "https://YOUR_BACKEND_DOMAIN/api/v1"
```

**Option B — From Local Clone (`local-agent/`):**

```powershell
cd local-agent
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Set `BACKEND_API_URL=http://127.0.0.1:8000/api/v1` and `LOCAL_AGENT_TOKEN` (matching the backend), then run:

```powershell
.\.venv\Scripts\python.exe -m local_agent.main
```

---

## Automated Tests & Verification

This repository includes automated unit and integration test suites for all three components (using isolated mocks/in-memory fixtures so they run without external API keys or a live database).

### How to Run the Tests

1. **Backend Tests & Linter:**
   ```powershell
   backend\.venv\Scripts\ruff.exe check backend/app backend/tests
   backend\.venv\Scripts\python.exe -m pytest backend/tests -q
   ```
2. **Local Agent Tests:**
   ```powershell
   local-agent\.venv\Scripts\python.exe -m pytest local-agent/tests -q
   ```
3. **Frontend Tests, TypeScript Check & Production Build:**
   ```powershell
   cd frontend
   npm test
   npx tsc --noEmit
   npm run build
   ```

### What the Tests Check and Why They Matter

- **AI Provider Health & Structured Analysis (`backend/tests/test_ai_phase4.py`, `test_ai_production_readiness.py`):** Verifies cloud provider default ordering (`gemini` → `groq` → `openai`), missing/invalid key handling (`not_configured`, `authentication_failed`), timeouts (`timeout`), secret redaction, and graceful rejection of malformed AI JSON responses—ensuring production deployments fail safely with clear user guidance instead of crashing or leaking secrets.
- **Setup Plans & Approval Gating (`backend/tests/test_setup_plans_phase6.py`, `frontend/src/test/setupPlans.test.tsx`):** Verifies that setup plans cannot be approved while required information is missing, sensitive permissions stay visible, and plan edits/approvals persist cleanly.
- **Local Agent Execution, Pairing & Config Safety (`local-agent/tests/test_local_agent_phase7.py`, `backend/tests/test_agent_pairing.py`):** Verifies single-use pairing code exchange (`POST /api/v1/agents/pair-code` / `/pair`), slotted `InstallResult` serialization, atomic IDE config backups/rollbacks, and secret-free client config generation so local user environments cannot be corrupted.
- **Frontend Workflows (`frontend/src/test/guidedSetup.test.tsx`, `phase9AgentWorkspace.test.tsx`, `integrationFeatures.test.tsx`):** Verifies the 5-step Guided Setup flow, AI Agent task planning/approval, Settings **Test AI connection** diagnostics, and backend-unreachable error states.

---

## Deployment & Screenshots

- **Live Web App:** [https://mcp-agent-five.vercel.app/](https://mcp-agent-five.vercel.app/)
- **Demo Video:** [docs/demo/prototype-demo.mp4](docs/demo/prototype-demo.mp4)
- For full Vercel + backend deployment instructions and required environment variables, see [docs/guides/vercel-deployment.md](docs/guides/vercel-deployment.md).
- Keep all real API keys and database credentials out of Git; never commit `.env` files.

### Screenshots

#### Dashboard
![Dashboard](docs/screenshots/dashboard.png)

#### Guided Setup
![Guided Setup](docs/screenshots/guided-setup.png)

#### Setup Plans
![Setup Plans](docs/screenshots/setup-plans.png)

#### Execution Monitor
![Execution Monitor](docs/screenshots/execution-monitor.png)

#### AI Agent
![AI Agent](docs/screenshots/ai-agent.png)
