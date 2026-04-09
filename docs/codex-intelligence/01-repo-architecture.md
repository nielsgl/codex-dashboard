# `openai/codex` Repository Architecture

## High-level Shape
The repository contains a Rust workspace (`codex-rs`) with many crates for CLI/runtime, protocol, state, tool integrations, and platform-specific sandboxing.

Key observed roots inside `codex-rs` include:
- Core runtime and UX: `core`, `cli`, `tui`, `exec`.
- App server stack: `app-server`, `app-server-protocol`, `app-server-client`.
- Persistence and telemetry: `state`, `analytics`, `feedback`.
- Tool/system integration: `codex-mcp`, `mcp-server`, `plugin`, `skills`, `connectors`.
- Execution/sandboxing: `exec`, `exec-server`, `sandboxing`, `linux-sandbox`, `windows-sandbox-rs`.

## Responsibility Map
| Subsystem | Primary Role | Key Crates/Areas | Notes |
|---|---|---|---|
| Interaction runtime | User-agent orchestration and turn lifecycle | `core`, `rollout`, `protocol` | Produces rollout/session artifacts and structured events. |
| CLI surfaces | Interactive and non-interactive entrypoints | `tui`, `exec`, `cli` | TUI writes logs to `~/.codex/log/codex-tui.log` by default. |
| App server | JSON-RPC bridge for rich clients (e.g., IDE extension) | `app-server`, `app-server-protocol`, `app-server-client` | Transport + method surface + notifications. |
| State layer | SQLite persistence and migration | `state` | Split DB model (state DB + logs DB). |
| MCP/apps/plugins | External capabilities | `codex-mcp`, `mcp-server`, `plugin`, `connectors` | Tool visibility and auth affect observability coverage. |
| Sandboxing/exec | Command isolation and process controls | `sandboxing`, `execpolicy`, platform sandbox crates | Needed when correlating command outcomes and policy denials. |

## Data/Control Flow (Conceptual)
1. Client (TUI/app-server client) submits user input.
2. Core runtime executes turn logic and tool integrations.
3. Rollout/session events are persisted in JSONL.
4. State runtime mirrors metadata into SQLite tables.
5. Logging layer batches tracing events into the logs DB.

## Interfaces Relevant For Dashboarding
- **App-server API**: canonical thread/turn/item lifecycle events.
- **State DB**: normalized query surface for thread-level and job-level metadata.
- **Logs DB**: high-volume event-level diagnostics and timing signal.
- **Session JSONL**: richer raw context for future forensic drilldown.

## Operational Implications for Dashboarding
- Use SQLite as the primary analytics backend for speed and stability.
- Treat session JSONL as a secondary, expensive source for deep inspection.
- Keep subsystem boundaries visible in metrics (runtime vs tools vs transport vs sandbox).
