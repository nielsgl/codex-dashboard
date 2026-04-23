# Codex Dashboard

A dashboard project for understanding Codex usage, runtime behavior, and operational trends.

## Current Status
Phase 1 (documentation and source mapping) is complete.  
Phase 2 (local dashboard MVP) is in progress with a working backend + frontend scaffold.

The repository now contains a detailed intelligence pack covering:
- `openai/codex` architecture and component relationships.
- `codex app-server` protocol, lifecycle, and event model.
- Logging/state persistence flow and SQLite lineage.
- Redacted local `~/.codex` inventory and data dictionary.
- A dashboard-ready observability metric catalog.

## Documentation Pack
Start here:
- [Codex Intelligence Index](./docs/codex-intelligence/00-index.md)

Deep dives:
- [Repo Architecture](./docs/codex-intelligence/01-repo-architecture.md)
- [App Server Deep Dive](./docs/codex-intelligence/02-app-server-deep-dive.md)
- [Logging Pipeline](./docs/codex-intelligence/03-logging-pipeline.md)
- [~/.codex Inventory](./docs/codex-intelligence/04-codex-home-inventory.md)
- [SQLite Data Dictionary](./docs/codex-intelligence/05-sqlite-data-dictionary.md)
- [Observability Catalog](./docs/codex-intelligence/06-observability-catalog.md)
- [Evidence Appendix](./docs/codex-intelligence/appendix-evidence.md)

## Security & Local Data Handling
Repository artifacts use strict redaction:
- No secrets/tokens/credential blobs.
- No full private prompt/message dumps.
- Sanitized examples only.

Application runtime behavior:
- The dashboard runs locally and may provide opt-in visibility into the user's own local telemetry.
- Redacted display remains the default mode.
- Unredacted views are local-only and must not be committed or shared.

## Run The Dashboard

### Prerequisites
- `uv` installed (Python package manager/runtime).
- Node.js 20+ and `npm`.
- Local Codex data available in `~/.codex` (default source for ingestion).

### Unified launcher
From the repository root, use a single command to run one or both services:

```bash
scripts/dev.sh all
```

Alias and single-service modes:

```bash
scripts/dev.sh both
scripts/dev.sh backend
scripts/dev.sh frontend
```

### 1) Backend setup (FastAPI + DuckDB)
```bash
cd backend
uv python pin 3.14
uv sync
```

Run backend:
```bash
cd backend
uv run uvicorn codex_dashboard_backend.main:app --host 127.0.0.1 --port 18731 --reload
```

Backend API base URL: `http://127.0.0.1:18731`

Interactive API docs (when backend is running):
- Swagger UI: `http://127.0.0.1:18731/docs`
- ReDoc: `http://127.0.0.1:18731/redoc`
- OpenAPI JSON: `http://127.0.0.1:18731/openapi.json`
- Live refresh WebSocket: `ws://127.0.0.1:18731/api/events/ws`

Endpoint catalog reference:
- [Backend API README](./backend/README.md)
- [Skill endpoint catalog](./.codex/skills/codex-api/references/endpoints.md)

Optional environment variables (prefix `CODEX_DASHBOARD_`):
- `CODEX_DASHBOARD_CODEX_HOME` (default: `~/.codex`)
- `CODEX_DASHBOARD_APP_DATA_DIR` (default: `~/.codex-dashboard`)
- `CODEX_DASHBOARD_DUCKDB_PATH` (default: `~/.codex-dashboard/analytics.duckdb`)
- `CODEX_DASHBOARD_PRICING_SOURCE_URL` (default: `https://openai.com/api/pricing/`)
- `CODEX_DASHBOARD_UNREDACTED_VIEWING_ENABLED` (default: `false`)
- `CODEX_DASHBOARD_SCHEDULER_ENABLED` (default: `true`)
- `CODEX_DASHBOARD_SCHEDULER_CRON` (default hourly: `0 * * * *`)
- `CODEX_DASHBOARD_LIVE_REFRESH_ENABLED` (default: `true`)
- `CODEX_DASHBOARD_LIVE_REFRESH_INTERVAL_SECONDS` (default: `10`)
- `CODEX_DASHBOARD_LIVE_REFRESH_STARTUP_DELAY_SECONDS` (default: `10`)
- `CODEX_DASHBOARD_API_HOST` (default: `127.0.0.1`)
- `CODEX_DASHBOARD_API_PORT` (default: `18731`)

### 2) Frontend setup (React + Vite + ECharts)
```bash
cd frontend
npm install
```

Run frontend:
```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Frontend URL: `http://127.0.0.1:5173`

Frontend-specific docs:
- [Frontend README](./frontend/README.md)

### 3) First refresh / ingest
After both services are running, trigger a manual refresh to ingest telemetry and compute analytics:

```bash
curl -X POST http://127.0.0.1:18731/api/refresh
```

Then reload the frontend to see populated KPIs/charts.
Use `http://127.0.0.1:5173/search` for message-level conversation search (fuzzy + stemmed).

## Development Commands

### Backend
```bash
cd backend
uv run pytest
uv run ruff check .
uv run mypy src
```

### Frontend
```bash
cd frontend
npm run test
npm run lint
npm run build
```
