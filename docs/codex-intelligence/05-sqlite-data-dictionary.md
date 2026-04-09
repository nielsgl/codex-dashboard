# SQLite Data Dictionary

Observed local DBs:
- `~/.codex/state_5.sqlite`
- `~/.codex/logs_1.sqlite`
- `~/.codex/sqlite/codex-dev.db`

Observed on: **2026-04-02**.

## 1) `state_5.sqlite`

### Table inventory and counts (snapshot)
| Table | Approx rows |
|---|---:|
| `threads` | 445 |
| `logs` | 257775 |
| `jobs` | 0 |
| `agent_jobs` | 0 |
| `agent_job_items` | 0 |
| `thread_spawn_edges` | 0 |
| `thread_dynamic_tools` | 23 |
| `stage1_outputs` | 0 |
| `backfill_state` | 1 |
| `_sqlx_migrations` | 22 |
| `sqlite_sequence` | internal |

### `threads`
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `id` | TEXT | Thread identifier | `<THREAD_ID>` | Primary key. |
| `rollout_path` | TEXT | Path to rollout JSONL | `<CODEX_HOME>/sessions/...jsonl` | Persisted source file. |
| `created_at` | INTEGER | Creation timestamp | `<EPOCH_SECONDS>` | Unix seconds. |
| `updated_at` | INTEGER | Last update timestamp | `<EPOCH_SECONDS>` | Unix seconds. |
| `source` | TEXT | Client/source kind | `vscode` | Example observed. |
| `model_provider` | TEXT | Provider id | `openai` | Example observed. |
| `cwd` | TEXT | Working directory | `<WORKSPACE_ROOT>` | User path should be normalized. |
| `title` | TEXT | Thread title preview | `<REDACTED_TITLE>` | User content. |
| `sandbox_policy` | TEXT | Sandbox mode | `<POLICY>` | e.g., workspace/danger modes. |
| `approval_mode` | TEXT | Approval policy | `<APPROVAL_MODE>` | Runtime behavior control. |
| `tokens_used` | INTEGER | Token usage aggregate | `<INT>` | Defaults to `0`. |
| `has_user_event` | INTEGER | User event seen flag | `0/1` | Boolean as int. |
| `archived` | INTEGER | Archived flag | `0/1` | Boolean as int. |
| `archived_at` | INTEGER | Archive timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `git_sha` | TEXT | Git commit hash | `<GIT_SHA>` | Nullable. |
| `git_branch` | TEXT | Git branch | `<BRANCH>` | Nullable. |
| `git_origin_url` | TEXT | Git remote URL | `<REMOTE_URL>` | Nullable. |
| `cli_version` | TEXT | Codex CLI version | `<VERSION>` | Added by migration. |
| `first_user_message` | TEXT | First user message preview | `<REDACTED_TEXT>` | Sensitive. |
| `agent_nickname` | TEXT | Agent nickname | `<NICKNAME>` | Nullable. |
| `agent_role` | TEXT | Agent role | `<ROLE>` | Nullable. |
| `memory_mode` | TEXT | Memory mode | `enabled` | Default observed. |
| `model` | TEXT | Explicit model id | `<MODEL_ID>` | Nullable. |
| `reasoning_effort` | TEXT | Model effort setting | `<EFFORT>` | Nullable. |
| `agent_path` | TEXT | Agent path | `<AGENT_PATH>` | Nullable. |

### `logs` (state DB)
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `id` | INTEGER | Log row id | `<INT>` | AUTOINCREMENT PK. |
| `ts` | INTEGER | Event seconds timestamp | `<EPOCH_SECONDS>` | Combine with `ts_nanos`. |
| `ts_nanos` | INTEGER | Nanosecond fraction | `<0..999999999>` | Ordering precision. |
| `level` | TEXT | Severity | `INFO/WARN/ERROR/...` | |
| `target` | TEXT | Logger target/module | `codex_core::...` | |
| `message` | TEXT | Message text | `<REDACTED_MESSAGE>` | May be null. |
| `module_path` | TEXT | Rust module path | `<MODULE_PATH>` | Nullable. |
| `file` | TEXT | Source filename | `<FILE_PATH>` | Nullable. |
| `line` | INTEGER | Source line | `<INT>` | Nullable. |
| `thread_id` | TEXT | Thread correlation | `<THREAD_ID>` | Nullable. |
| `process_uuid` | TEXT | Process correlation | `pid:<PID>:<UUID>` | Nullable. |
| `estimated_bytes` | INTEGER | Size estimate | `<INT>` | For pruning budgets. |

### `jobs`
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `kind` | TEXT | Job type | `<JOB_KIND>` | Composite PK (`kind`,`job_key`). |
| `job_key` | TEXT | Job key | `<JOB_KEY>` | Composite PK. |
| `status` | TEXT | Job status | `<STATUS>` | |
| `worker_id` | TEXT | Worker id | `<WORKER_ID>` | Nullable. |
| `ownership_token` | TEXT | Lease token | `<TOKEN>` | Nullable, sensitive. |
| `started_at` | INTEGER | Start timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `finished_at` | INTEGER | Finish timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `lease_until` | INTEGER | Lease deadline | `<EPOCH_SECONDS>` | Nullable. |
| `retry_at` | INTEGER | Retry timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `retry_remaining` | INTEGER | Retries left | `<INT>` | |
| `last_error` | TEXT | Last error summary | `<REDACTED_ERROR>` | Nullable. |
| `input_watermark` | INTEGER | Input cursor | `<INT>` | Nullable. |
| `last_success_watermark` | INTEGER | Success cursor | `<INT>` | Nullable. |

### `agent_jobs`
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `id` | TEXT | Agent job id | `<JOB_ID>` | PK. |
| `name` | TEXT | Job name | `<JOB_NAME>` | |
| `status` | TEXT | Job status | `<STATUS>` | |
| `instruction` | TEXT | Job instruction | `<REDACTED_TEXT>` | Sensitive. |
| `output_schema_json` | TEXT | Output schema | `<JSON_SCHEMA>` | Nullable. |
| `input_headers_json` | TEXT | Input column headers | `<JSON_ARRAY>` | |
| `input_csv_path` | TEXT | Input CSV path | `<PATH>` | |
| `output_csv_path` | TEXT | Output CSV path | `<PATH>` | |
| `auto_export` | INTEGER | Export flag | `0/1` | Boolean as int. |
| `created_at` | INTEGER | Created timestamp | `<EPOCH_SECONDS>` | |
| `updated_at` | INTEGER | Updated timestamp | `<EPOCH_SECONDS>` | |
| `started_at` | INTEGER | Started timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `completed_at` | INTEGER | Completed timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `last_error` | TEXT | Last error | `<REDACTED_ERROR>` | Nullable. |
| `max_runtime_seconds` | INTEGER | Runtime cap | `<INT>` | Nullable. |

### `agent_job_items`
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `job_id` | TEXT | Parent job id | `<JOB_ID>` | Part of composite PK. |
| `item_id` | TEXT | Item id | `<ITEM_ID>` | Part of composite PK. |
| `row_index` | INTEGER | Input row index | `<INT>` | |
| `source_id` | TEXT | Source id | `<SOURCE_ID>` | Nullable. |
| `row_json` | TEXT | Input payload | `<JSON_OBJECT>` | Sensitive. |
| `status` | TEXT | Item status | `<STATUS>` | |
| `assigned_thread_id` | TEXT | Execution thread | `<THREAD_ID>` | Nullable. |
| `attempt_count` | INTEGER | Attempts made | `<INT>` | Default `0`. |
| `result_json` | TEXT | Output payload | `<JSON_OBJECT>` | Nullable/sensitive. |
| `last_error` | TEXT | Last error | `<REDACTED_ERROR>` | Nullable. |
| `created_at` | INTEGER | Created timestamp | `<EPOCH_SECONDS>` | |
| `updated_at` | INTEGER | Updated timestamp | `<EPOCH_SECONDS>` | |
| `completed_at` | INTEGER | Completion timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `reported_at` | INTEGER | Reported timestamp | `<EPOCH_SECONDS>` | Nullable. |

### `thread_spawn_edges`
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `parent_thread_id` | TEXT | Parent thread | `<THREAD_ID>` | |
| `child_thread_id` | TEXT | Child thread | `<THREAD_ID>` | Primary key. |
| `status` | TEXT | Spawn edge status | `<STATUS>` | |

### `thread_dynamic_tools`
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `thread_id` | TEXT | Owning thread | `<THREAD_ID>` | Composite PK (`thread_id`,`position`). |
| `position` | INTEGER | Tool order | `<INT>` | |
| `name` | TEXT | Tool name | `<TOOL_NAME>` | |
| `description` | TEXT | Tool description | `<REDACTED_TEXT>` | |
| `input_schema` | TEXT | JSON schema for input | `<JSON_SCHEMA>` | |
| `defer_loading` | INTEGER | Deferred-load flag | `0/1` | Boolean as int. |

### `stage1_outputs`
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `thread_id` | TEXT | Thread id | `<THREAD_ID>` | PK. |
| `source_updated_at` | INTEGER | Source update timestamp | `<EPOCH_SECONDS>` | |
| `raw_memory` | TEXT | Raw memory snapshot | `<REDACTED_TEXT>` | Sensitive. |
| `rollout_summary` | TEXT | Summary text | `<REDACTED_TEXT>` | |
| `generated_at` | INTEGER | Generation timestamp | `<EPOCH_SECONDS>` | |
| `rollout_slug` | TEXT | Rollout slug | `<SLUG>` | Nullable. |
| `usage_count` | INTEGER | Usage count | `<INT>` | Nullable. |
| `last_usage` | INTEGER | Last use timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `selected_for_phase2` | INTEGER | Selection flag | `0/1` | |
| `selected_for_phase2_source_updated_at` | INTEGER | Snapshot timestamp | `<EPOCH_SECONDS>` | Nullable. |

### `backfill_state`
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `id` | INTEGER | Singleton row id | `1` | PK. |
| `status` | TEXT | Backfill status | `<STATUS>` | |
| `last_watermark` | TEXT | Last processed watermark | `<WATERMARK>` | Nullable. |
| `last_success_at` | INTEGER | Last success timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `updated_at` | INTEGER | Last update timestamp | `<EPOCH_SECONDS>` | |

### `_sqlx_migrations`
Standard sqlx migration tracking table (`version`, `description`, `installed_on`, `success`, `checksum`, `execution_time`).

### `sqlite_sequence`
Internal SQLite AUTOINCREMENT bookkeeping table. Not business-domain data.

## 2) `logs_1.sqlite`

### Table inventory and counts (snapshot)
| Table | Approx rows |
|---|---:|
| `logs` | 61677 |
| `_sqlx_migrations` | 2 |
| `sqlite_sequence` | internal |

### `logs` (dedicated logs DB)
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `id` | INTEGER | Log row id | `<INT>` | AUTOINCREMENT PK. |
| `ts` | INTEGER | Event seconds timestamp | `<EPOCH_SECONDS>` | |
| `ts_nanos` | INTEGER | Nanosecond fraction | `<0..999999999>` | |
| `level` | TEXT | Severity | `TRACE/DEBUG/INFO/...` | |
| `target` | TEXT | Logger target/module | `codex_core::...` | |
| `feedback_log_body` | TEXT | Rendered log body | `<REDACTED_LOG_BODY>` | Replaces old `message` column in this DB lineage. |
| `module_path` | TEXT | Module path | `<MODULE_PATH>` | Nullable. |
| `file` | TEXT | Source file | `<FILE_PATH>` | Nullable. |
| `line` | INTEGER | Source line | `<INT>` | Nullable. |
| `thread_id` | TEXT | Thread id | `<THREAD_ID>` | Nullable. |
| `process_uuid` | TEXT | Process UUID | `pid:<PID>:<UUID>` | Nullable. |
| `estimated_bytes` | INTEGER | Size estimate | `<INT>` | Pruning/partitioning aid. |

### `_sqlx_migrations`
Two migrations observed locally:
1. `logs` table creation.
2. `feedback_log_body` migration from prior message column shape.

### `sqlite_sequence`
Internal SQLite AUTOINCREMENT bookkeeping table. Not business-domain data.

## 3) `sqlite/codex-dev.db`

### Table inventory and counts (snapshot)
| Table | Approx rows |
|---|---:|
| `automations` | 0 |
| `automation_runs` | 0 |
| `inbox_items` | 0 |

### `automations`
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `id` | TEXT | Automation id | `<AUTOMATION_ID>` | PK. |
| `name` | TEXT | Display name | `<NAME>` | |
| `prompt` | TEXT | Task prompt | `<PROMPT>` | |
| `status` | TEXT | ACTIVE/PAUSED etc. | `<STATUS>` | Default ACTIVE. |
| `next_run_at` | INTEGER | Next run timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `last_run_at` | INTEGER | Last run timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `cwds` | TEXT | JSON list of CWDs | `[]` | Stored as text JSON. |
| `rrule` | TEXT | Schedule rule | `<RRULE>` | Text form. |
| `created_at` | INTEGER | Created timestamp | `<EPOCH_SECONDS>` | |
| `updated_at` | INTEGER | Updated timestamp | `<EPOCH_SECONDS>` | |
| `model` | TEXT | Model override | `<MODEL_ID>` | Nullable. |
| `reasoning_effort` | TEXT | Effort override | `<EFFORT>` | Nullable. |

### `automation_runs`
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `thread_id` | TEXT | Run thread id | `<THREAD_ID>` | PK. |
| `automation_id` | TEXT | Parent automation | `<AUTOMATION_ID>` | |
| `status` | TEXT | Run status | `<STATUS>` | |
| `read_at` | INTEGER | Read timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `thread_title` | TEXT | Thread title | `<REDACTED_TITLE>` | Nullable. |
| `source_cwd` | TEXT | CWD context | `<WORKSPACE_ROOT>` | Nullable. |
| `inbox_title` | TEXT | Inbox title | `<TITLE>` | Nullable. |
| `inbox_summary` | TEXT | Inbox summary | `<SUMMARY>` | Nullable. |
| `created_at` | INTEGER | Created timestamp | `<EPOCH_SECONDS>` | |
| `updated_at` | INTEGER | Updated timestamp | `<EPOCH_SECONDS>` | |
| `archived_user_message` | TEXT | Archived user msg | `<REDACTED_TEXT>` | Nullable, sensitive. |
| `archived_assistant_message` | TEXT | Archived assistant msg | `<REDACTED_TEXT>` | Nullable, sensitive. |
| `archived_reason` | TEXT | Archive reason | `<REASON>` | Nullable. |

### `inbox_items`
| Column | Type | Meaning | Example (redacted) | Notes |
|---|---|---|---|---|
| `id` | TEXT | Inbox item id | `<INBOX_ID>` | PK. |
| `title` | TEXT | Item title | `<TITLE>` | Nullable in schema. |
| `description` | TEXT | Item description | `<REDACTED_TEXT>` | Nullable. |
| `thread_id` | TEXT | Related thread | `<THREAD_ID>` | Nullable. |
| `read_at` | INTEGER | Read timestamp | `<EPOCH_SECONDS>` | Nullable. |
| `created_at` | INTEGER | Created timestamp | `<EPOCH_SECONDS>` | Nullable in current schema. |

## Cross-table Relationships
- `threads.id` <-> `logs.thread_id` for thread diagnostics (state DB).
- `threads.id` <-> `thread_dynamic_tools.thread_id`.
- `thread_spawn_edges.parent_thread_id/child_thread_id` self-relate across threads.
- `agent_jobs.id` <-> `agent_job_items.job_id`.
- `automations.id` <-> `automation_runs.automation_id`.
- `automation_runs.thread_id` can join to app-server/thread identifiers.

## Migration Lineage Notes
- State DB local migration level: **22 applied**, including model/effort and agent path columns.
- Upstream has a newer `0023_drop_logs.sql`; local DB still contains `state.logs` table.
- Logs DB local migration level: **2 applied**, using `feedback_log_body`.
