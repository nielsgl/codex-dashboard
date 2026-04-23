# Codex Dashboard Frontend

React + Vite dashboard UI for browsing Codex projects, threads, costs, and diagnostics.

## Prerequisites
- Node.js 20+
- `npm`

## Setup
```bash
cd frontend
npm install
```

## Run
```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Frontend URL: `http://127.0.0.1:5173`

Default backend target (if unset): `http://127.0.0.1:18731`
Live updates stream from: `ws://127.0.0.1:18731/api/events/ws`

Override backend base URL:
```bash
cd frontend
VITE_API_BASE_URL=http://127.0.0.1:19001 npm run dev -- --host 127.0.0.1 --port 5173
```

## Build and Test
```bash
cd frontend
npm run test
npm run lint
npm run build
npm run preview
```

## Backend Contract Notes
- `/api/projects` returns paginated envelope: `total`, `limit`, `offset`, `items`.
- `/api/projects/{project_id}/threads` returns paginated envelope.
- `/api/threads` supports either `project` (`project_id`) or `project_name` (mutually exclusive).
- `/api/search/messages` provides case-insensitive fuzzy/stemmed message-level search used by the `/search` page.
- `/api/events/ws` emits refresh lifecycle events (`refresh_started`, `refresh_completed`, `refresh_failed`); frontend auto-invalidates query caches on successful completion.

See full API references in:
- [Backend README](../backend/README.md)
- [Skill endpoint catalog](../.codex/skills/codex-api/references/endpoints.md)
