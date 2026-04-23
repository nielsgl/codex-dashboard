# Codex Dashboard Backend

FastAPI + DuckDB backend for local Codex telemetry ingestion and analytics.

## Prerequisites
- `uv`
- Python `3.14` (recommended; repo uses `uv python pin 3.14`)

## Setup
```bash
cd backend
uv sync
```

## Run
```bash
cd backend
uv run uvicorn codex_dashboard_backend.main:app --host 127.0.0.1 --port 18731 --reload
```

Default API base: `http://127.0.0.1:18731/api`

## API Docs
When the backend is running:
- Swagger UI: `http://127.0.0.1:18731/docs`
- ReDoc: `http://127.0.0.1:18731/redoc`
- OpenAPI JSON: `http://127.0.0.1:18731/openapi.json`
- Live refresh WebSocket: `ws://127.0.0.1:18731/api/events/ws`

Endpoint references:
- [Skill endpoint catalog](../.codex/skills/codex-api/references/endpoints.md)
- [Skill usage examples](../.codex/skills/codex-api/references/examples.md)

## Key Endpoints
- `GET /api/health`
- `POST /api/refresh`
- `GET /api/events/ws` (WebSocket live-refresh events)
- `GET /api/kpis`
- `GET /api/timeseries`
- `GET /api/projects` (paginated envelope)
- `GET /api/projects/{project_id}/threads` (paginated envelope)
- `GET /api/projects/{project_id}/worktrees`
- `GET /api/threads` (supports `project` or `project_name`, not both)
- `GET /api/threads/{thread_id}`
- `GET /api/search/messages` (case-insensitive fuzzy/stemmed conversation search)
- `GET /api/diagnostics/workflow/stalled-threads` (triage-focused diagnostics)
- `GET /api/models/mix`
- `GET /api/pricing/snapshots`
- `GET /api/pricing/snapshots/{snapshot_id}/models`
- `GET /api/pricing/model-timeline`
- `POST /api/pricing/backfill`
- `GET /api/pricing/cost-diagnostics`
- `POST /api/billing/import`

## Configuration
Environment variables use prefix `CODEX_DASHBOARD_`:
- `CODEX_DASHBOARD_CODEX_HOME` (default: `~/.codex`)
- `CODEX_DASHBOARD_APP_DATA_DIR` (default: `~/.codex-dashboard`)
- `CODEX_DASHBOARD_DUCKDB_PATH` (default: `~/.codex-dashboard/analytics.duckdb`)
- `CODEX_DASHBOARD_PRICING_SOURCE_URL` (default: `https://openai.com/api/pricing/`)
- `CODEX_DASHBOARD_UNREDACTED_VIEWING_ENABLED` (default: `false`)
- `CODEX_DASHBOARD_SCHEDULER_ENABLED` (default: `true`)
- `CODEX_DASHBOARD_SCHEDULER_CRON` (default: `0 * * * *`)
- `CODEX_DASHBOARD_LIVE_REFRESH_ENABLED` (default: `true`)
- `CODEX_DASHBOARD_LIVE_REFRESH_INTERVAL_SECONDS` (default: `10`)
- `CODEX_DASHBOARD_LIVE_REFRESH_STARTUP_DELAY_SECONDS` (default: `10`)
- `CODEX_DASHBOARD_API_HOST` (default: `127.0.0.1`)
- `CODEX_DASHBOARD_API_PORT` (default: `18731`)

## Tests and Quality
```bash
cd backend
uv run pytest
uv run ruff check .
uv run mypy src
```

Coverage gate:
- `pytest-cov` configured with `fail_under=90` for API route coverage.
