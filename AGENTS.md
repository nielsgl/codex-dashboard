# Repository Guidelines

## Project Structure & Module Organization
This repository is now a docs + application workspace:
- `docs/codex-intelligence/`: architecture, data, and observability documentation.
- `backend/`: FastAPI + DuckDB ingestion and analytics API.
- `frontend/`: React + Vite + ECharts dashboard UI.

Documentation content under `docs/codex-intelligence/` follows a numbered sequence:
- `00-index.md` is the entry point.
- `01-06` are topical deep dives.
- `appendix-evidence.md` captures reproducibility commands and sources.

Top-level files:
- `README.md`: project status and navigation.
- `LICENSE`: licensing.
- `.gitignore`: ignore rules for docs + backend/frontend development artifacts.

## Build, Test, and Development Commands
Backend (`uv` only):
- Add runtime deps: `uv add <package>`
- Add dev deps: `uv add --group dev <package>`
- Unified launcher (repo root): `scripts/dev.sh all` (`both`, `backend`, `frontend` also supported)
- Run app: `uv run uvicorn codex_dashboard_backend.main:app --reload --host 127.0.0.1 --port 18731`
- Run tests: `uv run pytest`
- Lint/format/type-check (if configured): `uv run ruff check .`, `uv run ruff format .`, `uv run mypy src`

Dependency policy for backend:
- Never use `pip install` or `uv pip install`.
- Never manually activate a virtualenv; always use `uv run ...`.

Frontend (`npm` only):
- Install deps: `npm install`
- Add runtime deps: `npm install <package>`
- Add dev deps: `npm install --dev <package>`
- Dev server: `npm run dev`
- Build: `npm run build`
- Test: `npm run test` (or `npm run test -- --run`)

Dependency policy for frontend:
- Never edit `package.json` by hand to add/remove dependencies.
- Always use npm commands for dependency changes.

## Coding Style & Naming Conventions
For Markdown docs:
- Use `#`, `##`, `###` headings with concise, descriptive titles.
- Prefer short sections, flat bullet lists, and explicit filenames/paths in backticks.
- Keep document filenames lowercase with hyphens; preserve numeric prefixes for ordered reading (for example, `07-implementation-plan.md`).
- Use fenced code blocks with language tags (for example, `bash`).

For application code:
- Prefer small, composable modules with explicit interfaces.
- Keep API payloads typed (`pydantic` on backend, TypeScript interfaces on frontend).
- Keep dashboard views redaction-safe by default (no raw private prompt/message content).

## Testing Guidelines
Backend:
- Add unit tests for transformation and cost logic.
- Add integration tests for ingestion and API endpoints.

Frontend:
- Add component/page tests for KPI rendering, filters, and drilldown flows.

Docs:
- Verify internal links and referenced paths resolve.
- Ensure factual claims are traceable to source links.

## Commit & Pull Request Guidelines
Use very small, atomic commits only: one logical change per commit, no mixed concerns.
- These rules are mandatory for all commit requests, including requests like "commit everything".
- Do not create checkpoint/squash-style commits unless the user explicitly asks to override this policy.
- If a user request conflicts with this policy, do not proceed directly; first propose an atomic commit split and wait for confirmation.

Commit format is mandatory: Commitizen style + scope + gitmoji.
- Pattern: `<gitmoji> <type>(<scope>): <subject>`
- Example: `📝 docs(index): clarify reading order`
- Example: `♻️ docs(logging): tighten redaction wording`
- Example: `✨ feat(api): add refresh and kpi endpoints`
- Example: `✅ test(frontend): cover project drilldown filters`
- Keep subjects short, imperative, and specific.
- Split work aggressively instead of batching unrelated edits.

For pull requests:
- Include a short summary, changed files, and rationale.
- Link related issue/task when available.
- Add before/after snippets or screenshots when changing rendered docs structure.

## Security & Redaction Policy
Repository artifacts and documentation require strict redaction:
- Never commit secrets, tokens, credentials, or full private prompt/message dumps.
- Sanitize local paths and data samples.
- Keep examples schema-shaped and non-identifying.

Application runtime behavior is local-user scoped:
- The local dashboard may provide opt-in access to the user's own unredacted local telemetry.
- Redacted mode must remain the default.
- Unredacted views must never be committed, exported, or shared as repository artifacts.
