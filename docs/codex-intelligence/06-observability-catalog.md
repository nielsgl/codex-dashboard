# Observability Catalog for Dashboard Planning

This catalog defines insight-ready metrics and slices using currently observed Codex data sources.

## Data Source Priority
1. `state_5.sqlite` (fast metadata aggregations)
2. `logs_1.sqlite` (high-volume runtime diagnostics)
3. `session_index.jsonl` / `sessions/*.jsonl` (rich sequence/context drilldown)
4. `log/codex-tui.log` (text diagnostics fallback)

## Metric Families

### A) Usage Volume
| Metric | Definition | Primary source | Query sketch |
|---|---|---|---|
| Threads created/day | Count of new threads per day | `state.threads` | Group by `date(created_at)` |
| Active threads/day | Distinct threads updated/day | `state.threads` | Group by `date(updated_at)` |
| Archive rate | Archived / total threads | `state.threads` | `sum(archived)/count(*)` |
| Sessions retained | Active vs archived session files | filesystem | File counts by location |

### B) Model Mix and Runtime Defaults
| Metric | Definition | Primary source | Query sketch |
|---|---|---|---|
| Provider distribution | Thread counts by `model_provider` | `state.threads` | Group by provider |
| Model distribution | Thread counts by `model` | `state.threads` | Group by model, null bucket |
| Effort distribution | Counts by `reasoning_effort` | `state.threads` | Group by effort/null |
| CLI version mix | Counts by `cli_version` | `state.threads` | Group by version |

### C) Tool and Integration Signals
| Metric | Definition | Primary source | Query sketch |
|---|---|---|---|
| Dynamic tool registration | Tools per thread | `state.thread_dynamic_tools` | Count tools, group by thread/tool name |
| MCP instability hints | Startup/list failures over time | `codex-tui.log`, `logs` targets | grep/target filtering |
| Spawned thread graph | Parent/child thread edges | `state.thread_spawn_edges` | graph count/status |

### D) Reliability and Error Signals
| Metric | Definition | Primary source | Query sketch |
|---|---|---|---|
| Log level rate | TRACE/DEBUG/INFO/WARN/ERROR ratios | `logs_1.logs` | Group by level over time |
| Error target hotspots | Most frequent error targets | `logs_1.logs` | `where level in ('ERROR','WARN')` group by target |
| Threadless error volume | Errors without `thread_id` | `logs_1.logs` | `thread_id is null` bucket |
| Process churn | Distinct `process_uuid` per day | `logs_1.logs` | Distinct count by date |

### E) Performance and Capacity Proxies
| Metric | Definition | Primary source | Query sketch |
|---|---|---|---|
| Log ingestion volume | Rows/minute | `logs_1.logs` | Time bucket counts |
| Partition pressure proxy | Sum `estimated_bytes` by partition key | `logs_1.logs` | Group by thread/process/null |
| State growth trend | Row growth per table | `state_5` + snapshots | Daily table counts |

### F) User Workflow and Cadence
| Metric | Definition | Primary source | Query sketch |
|---|---|---|---|
| Prompt cadence | History entries/day | `history.jsonl` | Group by timestamp day |
| Thread rename usage | Named vs untitled threads | `state.threads.title` | Heuristic buckets |
| Workspace distribution | Thread counts by normalized cwd | `state.threads.cwd` | Normalize path roots first |

## Dashboard Modules (Phase 2-ready)
1. **Executive overview**: daily active threads, archive rate, error rate.
2. **Runtime health**: log level trends, top error targets, process churn.
3. **Model usage**: provider/model/effort distribution + drift.
4. **Workflow explorer**: thread lifecycle, tool registration, spawned graph.
5. **Drilldown panel**: select thread -> inspect related logs and session events.

## Redaction-safe Display Rules
- Show path segments only at normalized workspace root level.
- Do not show raw prompt/message bodies in default views.
- Keep `auth`/token material fully excluded from ingestion.

## Operational Readiness Notes
- Favor scheduled ETL into an analytics store (or materialized SQLite views) for heavy dashboards.
- Keep event-level queries bounded by time range and target filters.
- Add schema-version guards (migration level checks) before query execution.
