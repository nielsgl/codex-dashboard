# `codex app-server` Deep Dive

## Protocol and Transport
`codex app-server` uses JSON-RPC 2.0 style messages (JSONL over stdio by default), with optional experimental websocket transport.

Supported transport modes:
- `stdio://` (default): newline-delimited JSON.
- `ws://IP:PORT` (experimental): one message per websocket text frame.

Websocket mode includes health probes (`/readyz`, `/healthz`) and supports auth modes via flags (capability token or signed bearer token).

## Connection Lifecycle
1. Client sends `initialize` with `clientInfo`.
2. Client sends `initialized` notification.
3. Client starts/resumes/forks a thread.
4. Client starts turn(s) and receives streaming notifications.
5. Turn completes or is interrupted.

## Core Interaction Model
- **Thread**: long-lived conversation container.
- **Turn**: user input + agent execution cycle.
- **Item**: atomic unit (user message, agent message delta, tool invocation, reasoning item, command output, etc.).

## Event Surface (Representative)
| Source | Trigger | Stored fields | Queryability |
|---|---|---|---|
| `thread/started` notification | Thread creation/fork start | thread id, metadata, status | Correlate with thread counts, creation rate. |
| `turn/started` notification | Turn begins | turn id, thread id, status | Turn-level throughput and latency windows. |
| `item/*` notifications | Item lifecycle/deltas | item type, role/tool payload, progress | Tool usage and message streaming activity. |
| `turn/completed` notification | Turn ends | status, usage/tokens | Completion/interrupt/error rate and usage analytics. |
| `thread/status/changed` | Loaded thread state transitions | thread id, status | Useful for active session telemetry. |

## API Areas Relevant to Insights
- Thread CRUD/list/read/archive/unarchive/name/rollback APIs.
- Turn start/steer/interrupt APIs.
- Command execution APIs (`command/exec*`).
- FS operation APIs (`fs/*`).
- Model/config/discovery APIs (`model/list`, `config/read`, etc.).
- Integrations (`skills/list`, `plugin/*`, MCP OAuth/status APIs).

## Backpressure and Reliability
The server uses bounded queues. Under saturation, requests can fail with retryable overload JSON-RPC error (`-32001`). Clients should retry with exponential backoff + jitter.

## Observability and Logging Controls
- `RUST_LOG`: filtering/verbosity.
- `LOG_FORMAT=json`: JSON tracing lines to stderr.

## Security and Auth Notes
- Non-loopback websocket listeners require explicit auth configuration to avoid unauthenticated remote access exposure.
- Connection metadata (`clientInfo.name`) is important for compliance logging contexts.

## Operational Implications for Dashboarding
- Capture lifecycle metrics at thread/turn/item boundaries, not only final responses.
- Track overload signals separately from model/runtime failures.
- Include transport/auth mode context in diagnostics dashboards for incident triage.
