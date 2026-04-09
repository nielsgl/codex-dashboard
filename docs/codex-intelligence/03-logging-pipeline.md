# Logging and Persistence Pipeline

## End-to-end Flow
1. Codex runtime emits tracing events.
2. `codex_state::log_db` layer captures events (`on_event`) and enriches with context.
3. Events are queued in memory and batch-flushed to SQLite logs DB.
4. State runtime exposes query methods over logs and metadata.

## Runtime Logging Controls
- `RUST_LOG` controls log level filtering.
- TUI default writes to `~/.codex/log/codex-tui.log`.
- `codex exec` defaults to inline error-level output.
- `LOG_FORMAT=json` can emit JSON-formatted logs to stderr in app-server contexts.

## Log DB Writer Behavior (from source)
- Queue capacity: `512` events.
- Batch flush size: `128` events.
- Flush interval: `2s`.
- Each process gets a stable per-process UUID like `pid:<pid>:<uuid>`.

## Correlation Fields
| Source | Trigger | Stored fields | Queryability |
|---|---|---|---|
| Tracing event | Any runtime event | `ts`, `ts_nanos`, `level`, `target`, `feedback_log_body`, `module_path`, `file`, `line` | Time series by target/level/module. |
| Span context enrich | Span with `thread_id` | `thread_id` | Thread-scoped troubleshooting. |
| Process enrichment | Process start + event write | `process_uuid` | Partitioning threadless logs by process. |
| Size accounting | Insert/update path | `estimated_bytes` | Retention and pruning effectiveness. |

## State vs Logs DB Split
- `state_5.sqlite`: thread metadata + operational tables.
- `logs_1.sqlite`: dedicated high-volume logs table.
- Split reduces lock contention and keeps metadata operations responsive.

## Local Observed Signals (Sanitized)
- `state_5.sqlite` has thread + control tables and no active agent jobs in this snapshot.
- `logs_1.sqlite` contains high-volume tracing rows with thread-scoped and threadless entries.
- `codex-tui.log` includes MCP startup/status/error lines useful for integration diagnostics.

## Time Semantics Note
`ts` in SQLite appears as epoch seconds; combine with `ts_nanos` for sub-second ordering.

## Operational Implications for Dashboarding
- Build two pipelines: metadata aggregates from state DB, event diagnostics from logs DB.
- Always retain `thread_id` and `process_uuid` dimensions for attribution.
- Add ingestion lag/flush health checks when reading near-real-time logs.

## Thread Freshness Caveat
- Session rollout files in `~/.codex/sessions/...` can appear before the corresponding row is materialized in `state_5.sqlite.threads`.
- Dashboard ingestion should treat `state_5.sqlite` as canonical when present, but may use a bounded metadata-only fallback from recent rollout `session_meta` records for newly created thread IDs.
- Fallback logic should fail open (skip malformed or partial files) so refresh operations remain resilient.
