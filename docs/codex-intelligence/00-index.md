# Codex Intelligence Documentation Pack

## Purpose
This pack documents how Codex is structured and how local Codex telemetry/state is stored, so we can design a usage-insights dashboard on top of stable data sources.

Date of local observation: **2026-04-02**.

## Scope
- Upstream project architecture: `openai/codex`.
- `codex app-server` protocol and lifecycle behavior.
- End-to-end logging/state persistence path.
- Local `~/.codex` inventory and SQLite data dictionary.
- Observability metric catalog for dashboard planning (no dashboard implementation in this phase).

## Redaction Standard (Strict)
- Credentials, tokens, and auth material are never copied.
- User-identifying paths are normalized where possible.
- Prompt/message bodies are not copied in full.
- Examples are schema-shaped and sanitized.

## Document Map
1. [01-repo-architecture.md](./01-repo-architecture.md)
2. [02-app-server-deep-dive.md](./02-app-server-deep-dive.md)
3. [03-logging-pipeline.md](./03-logging-pipeline.md)
4. [04-codex-home-inventory.md](./04-codex-home-inventory.md)
5. [05-sqlite-data-dictionary.md](./05-sqlite-data-dictionary.md)
6. [06-observability-catalog.md](./06-observability-catalog.md)
7. [appendix-evidence.md](./appendix-evidence.md)

## Glossary
- **Thread**: Persistent conversation container.
- **Turn**: Single user->agent interaction cycle within a thread.
- **Item**: Atomic event/content unit inside a turn.
- **State DB**: Main metadata SQLite DB (`state_5.sqlite`).
- **Logs DB**: Dedicated log SQLite DB (`logs_1.sqlite`).
- **WAL/SHM**: SQLite journaling/shared memory sidecar files.

## Source Priority
1. Upstream source/docs in `openai/codex`.
2. Local observed files and schemas under `~/.codex`.

## Reading Order
- Start at architecture (`01`, `02`, `03`).
- Then move to concrete local storage (`04`, `05`).
- End with dashboard-ready metric opportunities (`06`).
