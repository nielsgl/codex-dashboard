# Appendix: Evidence and Reproducibility

## Upstream Sources
- Root repository: <https://github.com/openai/codex>
- Rust workspace overview: <https://raw.githubusercontent.com/openai/codex/main/codex-rs/README.md>
- App server reference: <https://raw.githubusercontent.com/openai/codex/main/codex-rs/app-server/README.md>
- Config docs pointer: <https://raw.githubusercontent.com/openai/codex/main/docs/config.md>
- Install/logging docs pointer: <https://raw.githubusercontent.com/openai/codex/main/docs/install.md>
- State runtime source: <https://raw.githubusercontent.com/openai/codex/main/codex-rs/state/src/runtime.rs>
- Log DB layer source: <https://raw.githubusercontent.com/openai/codex/main/codex-rs/state/src/log_db.rs>
- State migrations dir: <https://api.github.com/repos/openai/codex/contents/codex-rs/state/migrations>
- Logs migrations dir: <https://api.github.com/repos/openai/codex/contents/codex-rs/state/logs_migrations>

## Local Observation Commands (Sanitized)
```bash
# Top-level ~/.codex inventory
ls -la ~/.codex
find ~/.codex -maxdepth 2 -mindepth 1 | sort

# Session/archive counts
find ~/.codex/sessions -type f | wc -l
find ~/.codex/archived_sessions -type f | wc -l
find ~/.codex/shell_snapshots -type f | wc -l

# SQLite table discovery
sqlite3 ~/.codex/state_5.sqlite ".tables"
sqlite3 ~/.codex/logs_1.sqlite ".tables"
sqlite3 ~/.codex/sqlite/codex-dev.db ".tables"

# SQLite schema introspection
sqlite3 ~/.codex/state_5.sqlite "PRAGMA table_info(threads);"
sqlite3 ~/.codex/state_5.sqlite "PRAGMA table_info(logs);"
sqlite3 ~/.codex/logs_1.sqlite "PRAGMA table_info(logs);"

# Snapshot counts
sqlite3 ~/.codex/state_5.sqlite "SELECT 'threads', count(*) FROM threads UNION ALL SELECT 'logs', count(*) FROM logs;"
sqlite3 ~/.codex/logs_1.sqlite "SELECT count(*) FROM logs;"

# Migration status
sqlite3 ~/.codex/state_5.sqlite "SELECT version, description FROM _sqlx_migrations ORDER BY version;"
sqlite3 ~/.codex/logs_1.sqlite "SELECT version, description FROM _sqlx_migrations ORDER BY version;"
```

## Data Quality Notes
- Counts are point-in-time snapshots and will change as Codex runs.
- Some session payload fields are highly sensitive; only schema-shaped samples are included in docs.
- Local DB schema can lag upstream migration head; always verify `_sqlx_migrations` before relying on fields.

## Validation Checklist Used
- Coverage: all discovered top-level `~/.codex` categories documented.
- Coverage: all observed local tables in `state_5.sqlite`, `logs_1.sqlite`, `codex-dev.db` documented.
- Redaction: no raw credential blobs or full private message dumps included.
- Traceability: architecture/logging claims tied to upstream source links.
