# `~/.codex` Inventory (Redacted)

Observed on: **2026-04-02**.

## Top-level Taxonomy
| Path | Type | Purpose | Notes |
|---|---|---|---|
| `.codex-global-state.json` | file | Desktop/UI global state | Appearance, pinned threads, workspace hints. |
| `.personality_migration` | file | Migration marker | Internal migration sentinel file. |
| `auth.json` | file | Auth mode + token container | Sensitive; not copied. |
| `config.toml` | file | User config | Model defaults, projects, MCP settings, feature flags. |
| `history.jsonl` | file | Prompt history shortcuts | Session id + timestamp + short text entries. |
| `log/` | dir | TUI runtime logs | Includes `codex-tui.log`. |
| `logs_1.sqlite` (+wal/shm) | file set | Dedicated logs DB | High-volume tracing records. |
| `state_5.sqlite` (+wal/shm) | file set | Main state DB | Thread metadata + control tables. |
| `session_index.jsonl` | file | Thread index | Thread id/name/updated timestamp. |
| `sessions/` | dir | Active session rollouts | JSONL event streams grouped by date path. |
| `archived_sessions/` | dir | Archived rollouts | Thread JSONL files moved out of active tree. |
| `shell_snapshots/` | dir | Shell environment snapshots | Captures functions/aliases context for shell execution. |
| `skills/` | dir | Installed skills | Includes system and custom skill trees. |
| `plugins/` | dir | Plugin cache/state | Plugin marketplace/cache artifacts. |
| `sqlite/` | dir | Auxiliary SQLite DBs | Includes `codex-dev.db` (automations/inbox metadata). |
| `models_cache.json` | file | Cached model catalog | Version/etag/fetched metadata. |
| `rules/` | dir | Approval/prefix rules | `default.rules` contains command prefix allow rules. |
| `prompts/` | dir | Prompt assets | Empty in this snapshot. |
| `memories/` | dir | Memory files | Empty in this snapshot. |
| `worktrees/` | dir | Ephemeral worktree dirs | Thread/workflow-specific checkouts. |
| `.tmp/`, `tmp/`, `cache/`, `vendor_imports/` | dirs | Temp/cache/import support | Runtime/internal support artifacts. |
| `version.json` | file | Version check state | Latest version, check timestamp. |
| `AGENTS.md` | file | Local agent instruction file | Present (empty in this snapshot). |

## Representative File Structures (Redacted)
### `config.toml`
```toml
model = "<MODEL_ID>"
model_reasoning_effort = "<EFFORT>"
personality = "<PERSONALITY>"

[features]
rmcp_client = true

[mcp_servers.<name>]
...

[projects."<ABSOLUTE_PATH>"]
trust_level = "trusted"
```

### `session_index.jsonl`
```json
{"id":"<THREAD_ID>","thread_name":"<THREAD_TITLE>","updated_at":"<ISO8601>"}
```

### `history.jsonl`
```json
{"session_id":"<THREAD_ID>","ts":<EPOCH_SECONDS>,"text":"<SHORT_USER_TEXT>"}
```

### Session rollout JSONL (`sessions/YYYY/MM/DD/*.jsonl`)
```json
{"timestamp":"<ISO8601>","type":"session_meta","payload":{...}}
{"timestamp":"<ISO8601>","type":"response_item","payload":{...}}
{"timestamp":"<ISO8601>","type":"event_msg","payload":{...}}
{"timestamp":"<ISO8601>","type":"turn_context","payload":{...}}
```

## Snapshot Counts (Local)
- Session files: `295`
- Archived session files: `163`
- Shell snapshot files: `8`

## Logging/Diagnostics Surfaces in `~/.codex`
| Source | Trigger | Stored fields | Queryability |
|---|---|---|---|
| `log/codex-tui.log` | TUI runtime behavior | timestamp, level, text line | `tail`, grep target strings, incident timeline. |
| `sessions/*.jsonl` | Thread/turn execution | typed event payload objects | Deep sequence reconstruction and item-level analytics. |
| `session_index.jsonl` | Thread list updates | thread id/title/update time | Lightweight thread index joins. |

## Redaction Notes
- Absolute paths should be normalized in shared docs/UI (`<WORKSPACE_ROOT>`).
- Never expose `auth.json` raw contents.
- Session message/prompt bodies should be sampled structurally, never dumped fully.
