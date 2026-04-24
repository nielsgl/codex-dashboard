from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Literal
from typing import Optional

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile, WebSocket
from starlette.websockets import WebSocketDisconnect

from ..db import ensure_db, get_connection
from ..config import settings
from ..ingest.local import (
    TOKEN_RE,
    normalize_search_text,
    read_latest_session_cwd_map,
    stem_search_text,
    read_thread_chat_turn_breakdown,
    read_thread_token_usage_from_rollout,
    read_thread_transcript_redacted,
)
from ..services.live_refresh import LiveRefreshCoordinator
from ..services.pipeline import pipeline_service

router = APIRouter(prefix="/api", tags=["dashboard"])
TOOL_SIGNAL_RE = re.compile(
    r"\b(exec_command|write_stdin|apply_patch|uv run|npm run|pytest|ruff|git (?:status|diff|add|commit|push|pull))\b",
    re.IGNORECASE,
)
APPLY_PATCH_SIGNAL_RE = re.compile(r"\bapply_patch\b|\*\*\* Begin Patch", re.IGNORECASE)
SEARCH_PREFILTER_CAP = 100_000
SEARCH_FUZZY_FALLBACK_CAP = 20_000


def _is_local_request(request: Request) -> bool:
    if request.client is None:
        return False
    return request.client.host in {"127.0.0.1", "::1", "localhost"}


def _trigram_set(value: str) -> set[str]:
    padded = f"  {value}  "
    if len(padded) < 3:
        return {padded}
    return {padded[i : i + 3] for i in range(len(padded) - 2)}


def _trigram_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    ga = _trigram_set(a)
    gb = _trigram_set(b)
    denom = len(ga | gb)
    if denom == 0:
        return 0.0
    return len(ga & gb) / denom


def _fuzzy_score(
    query_tokens: list[str],
    query_stems: set[str],
    text_normalized: str,
    text_stemmed: str,
) -> float:
    if not text_normalized:
        return 0.0

    stem_tokens = {token for token in text_stemmed.split() if token}
    stem_overlap = (
        len(query_stems & stem_tokens) / len(query_stems) if query_stems else 0.0
    )

    text_tokens = TOKEN_RE.findall(text_normalized)[:800]
    token_similarity = 0.0
    prefix_similarity = 0.0
    if query_tokens and text_tokens:
        best_scores: list[float] = []
        prefix_scores: list[float] = []
        for q_token in query_tokens:
            best = 0.0
            prefix_best = 0.0
            for token in text_tokens:
                sim = _trigram_similarity(q_token, token)
                if sim > best:
                    best = sim
                    if best >= 1.0:
                        break
                if token.startswith(q_token) or q_token.startswith(token):
                    # Reward strong prefix/partial matches (e.g. elicitat -> elicitation).
                    prefix_len = min(len(q_token), len(token))
                    norm = max(len(q_token), len(token), 1)
                    prefix_best = max(prefix_best, prefix_len / norm)
            best_scores.append(best)
            prefix_scores.append(prefix_best)
        token_similarity = sum(best_scores) / len(best_scores)
        prefix_similarity = sum(prefix_scores) / len(prefix_scores)

    weighted = (0.55 * stem_overlap) + (0.25 * token_similarity) + (0.20 * prefix_similarity)
    typo_only_fallback = (0.50 * token_similarity) + (0.20 * prefix_similarity)
    return max(weighted, typo_only_fallback)


def _build_snippet_and_ranges(text: str, query_tokens: list[str], max_len: int = 220) -> tuple[str, list[dict[str, int]]]:
    source = text or ""
    lowered = source.lower()
    position = -1
    for token in query_tokens:
        if not token:
            continue
        idx = lowered.find(token)
        if idx >= 0 and (position < 0 or idx < position):
            position = idx

    if position < 0:
        start = 0
    else:
        start = max(0, position - 80)
    end = min(len(source), start + max_len)
    snippet = source[start:end]
    snippet_lower = snippet.lower()

    ranges: list[dict[str, int]] = []
    for token in query_tokens:
        if len(token) < 2:
            continue
        for match in re.finditer(re.escape(token), snippet_lower):
            ranges.append({"start": int(match.start()), "end": int(match.end())})

    if len(snippet) < len(source) and end < len(source):
        snippet = snippet.rstrip() + " ..."

    return snippet, ranges[:16]


@router.get("/health")
def health() -> dict:
    ensure_db()
    with get_connection() as con:
        latest = con.execute(
            "SELECT run_id, completed_at, status FROM system_runs ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        has_schema = con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='main'").fetchone()[0]

    return {
        "status": "ok",
        "schema_tables": int(has_schema),
        "last_run": {
            "run_id": latest[0],
            "completed_at": str(latest[1]) if latest else None,
            "status": latest[2] if latest else None,
        }
        if latest
        else None,
    }


def _live_refresh(request: Request) -> LiveRefreshCoordinator | None:
    return getattr(request.app.state, "live_refresh", None)


@router.post("/refresh")
async def refresh(request: Request) -> dict:
    coordinator = _live_refresh(request)
    if coordinator is None:
        run_id = pipeline_service.run_refresh()
        return {"run_id": run_id, "status": "success"}

    result = await coordinator.trigger_refresh(source="manual")
    return {"run_id": result.run_id, "status": result.status}


@router.websocket("/events/ws")
async def events_ws(websocket: WebSocket):
    coordinator = getattr(websocket.app.state, "live_refresh", None)
    if coordinator is None:
        await websocket.close(code=1011)
        return

    await coordinator.broadcaster.connect(websocket)
    await websocket.send_json(
        {
            "event_type": "refresh_status",
            "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
            "run_id": None,
            "status": "connected",
            "source": "ws",
            "changes": None,
            "last_refresh_at": coordinator.last_refresh_at,
        }
    )
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await coordinator.broadcaster.disconnect(websocket)


@router.get("/kpis")
def kpis(
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    project: Optional[str] = None,
    include_silent: bool = Query(True, alias="include_silent"),
) -> dict:
    ensure_db()
    date_field = "date" if include_silent else "u.date"
    project_field = "project_id" if include_silent else "u.project_id"
    filters = ["1=1"]
    params: list = []

    if from_date:
        filters.append(f"{date_field} >= ?")
        params.append(from_date)
    if to_date:
        filters.append(f"{date_field} <= ?")
        params.append(to_date)
    if project:
        filters.append(f"{project_field} = ?")
        params.append(project)

    where = " AND ".join(filters)

    with get_connection() as con:
        if include_silent:
            row = con.execute(
                f"""
                SELECT
                  COUNT(DISTINCT thread_id) AS total_threads,
                  SUM(tokens_total) AS total_tokens,
                  SUM(message_events) AS total_log_events,
                  SUM(chat_turn_events) AS total_chat_turn_events,
                  SUM(estimated_cost_usd) AS estimated_cost,
                  SUM(COALESCE(reported_cost_usd, 0)) AS reported_cost,
                  SUM(COALESCE(reported_cost_usd, estimated_cost_usd)) AS reconciled_cost
                FROM fact_thread_cost_daily c
                JOIN fact_thread_usage_daily u USING(date, thread_id, project_id)
                WHERE {where}
                """,
                params,
            ).fetchone()
        else:
            row = con.execute(
                f"""
                WITH active_threads AS (
                  SELECT thread_id
                  FROM fact_thread_usage_daily
                  GROUP BY thread_id
                  HAVING SUM(COALESCE(message_events, 0)) > 0
                     OR SUM(COALESCE(chat_turn_events, 0)) > 0
                )
                SELECT
                  COUNT(DISTINCT u.thread_id) AS total_threads,
                  SUM(u.tokens_total) AS total_tokens,
                  SUM(u.message_events) AS total_log_events,
                  SUM(u.chat_turn_events) AS total_chat_turn_events,
                  SUM(c.estimated_cost_usd) AS estimated_cost,
                  SUM(COALESCE(c.reported_cost_usd, 0)) AS reported_cost,
                  SUM(COALESCE(c.reported_cost_usd, c.estimated_cost_usd)) AS reconciled_cost
                FROM fact_thread_usage_daily u
                JOIN active_threads a ON a.thread_id = u.thread_id
                LEFT JOIN fact_thread_cost_daily c ON c.thread_id = u.thread_id AND c.date = u.date
                WHERE {where}
                """,
                params,
            ).fetchone()

    return {
        "total_threads": int(row[0] or 0),
        "total_tokens": float(row[1] or 0),
        "total_log_events": int(row[2] or 0),
        "total_chat_turn_events": int(row[3] or 0),
        "estimated_cost_usd": float(row[4] or 0),
        "reported_cost_usd": float(row[5] or 0),
        "reconciled_cost_usd": float(row[6] or 0),
    }


@router.get("/timeseries")
def timeseries(
    metric: Literal["tokens", "estimated_cost", "reported_cost", "error_rate"] = "tokens",
    grain: Literal["day", "week", "month"] = "day",
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    project: Optional[str] = None,
    include_silent: bool = Query(True, alias="include_silent"),
) -> dict:
    ensure_db()
    metric_sql = {
        "tokens": "SUM(tokens_total)",
        "estimated_cost": "SUM(estimated_cost_usd)",
        "reported_cost": "SUM(reported_cost_usd)",
        "error_rate": "AVG(error_rate)",
    }[metric]

    bucket = {"day": "date", "week": "date_trunc('week', date)", "month": "date_trunc('month', date)"}[grain]

    date_field = "date" if include_silent else "u.date"
    project_field = "project_id" if include_silent else "u.project_id"
    filters = ["1=1"]
    params: list = []
    if from_date:
        filters.append(f"{date_field} >= ?")
        params.append(from_date)
    if to_date:
        filters.append(f"{date_field} <= ?")
        params.append(to_date)
    if project:
        filters.append(f"{project_field} = ?")
        params.append(project)

    with get_connection() as con:
        if include_silent:
            rows = con.execute(
                f"""
                SELECT {bucket} AS bucket, {metric_sql} AS value
                FROM fact_project_rollup_daily
                WHERE {' AND '.join(filters)}
                GROUP BY 1
                ORDER BY 1
                """,
                params,
            ).fetchall()
        else:
            filtered_metric_sql = {
                "tokens": "SUM(u.tokens_total)",
                "estimated_cost": "SUM(COALESCE(c.estimated_cost_usd, 0))",
                "reported_cost": "SUM(COALESCE(c.reported_cost_usd, 0))",
                "error_rate": "CASE WHEN SUM(u.message_events) = 0 THEN 0 "
                "ELSE CAST(SUM(u.error_events) AS DOUBLE) / CAST(SUM(u.message_events) AS DOUBLE) END",
            }[metric]
            filtered_bucket = {"day": "u.date", "week": "date_trunc('week', u.date)", "month": "date_trunc('month', u.date)"}[grain]
            rows = con.execute(
                f"""
                WITH active_threads AS (
                  SELECT thread_id
                  FROM fact_thread_usage_daily
                  GROUP BY thread_id
                  HAVING SUM(COALESCE(message_events, 0)) > 0
                     OR SUM(COALESCE(chat_turn_events, 0)) > 0
                )
                SELECT {filtered_bucket} AS bucket, {filtered_metric_sql} AS value
                FROM fact_thread_usage_daily u
                JOIN active_threads a ON a.thread_id = u.thread_id
                LEFT JOIN fact_thread_cost_daily c ON c.thread_id = u.thread_id AND c.date = u.date
                WHERE {' AND '.join(filters)}
                GROUP BY 1
                ORDER BY 1
                """,
                params,
            ).fetchall()

    return {
        "metric": metric,
        "grain": grain,
        "points": [{"bucket": str(r[0]), "value": float(r[1] or 0)} for r in rows],
    }


@router.get("/projects")
def projects(
    include_silent: bool = Query(True, alias="include_silent"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict:
    ensure_db()
    with get_connection() as con:
        if include_silent:
            rows = con.execute(
                """
                SELECT p.project_id, p.project_name, p.cwd_normalized,
                       COALESCE(SUM(r.tokens_total), 0) AS tokens_total,
                       COALESCE(SUM(r.log_events_total), 0) AS log_events_total,
                       COALESCE(SUM(r.chat_turn_events_total), 0) AS chat_turn_events_total,
                       COALESCE(SUM(r.estimated_cost_usd), 0) AS estimated_cost,
                       COALESCE(SUM(r.reported_cost_usd), 0) AS reported_cost,
                       COALESCE(t.threads_active, 0) AS threads_active,
                       COALESCE(AVG(r.error_rate), 0) AS error_rate
                FROM dim_project p
                LEFT JOIN fact_project_rollup_daily r ON r.project_id = p.project_id
                LEFT JOIN (
                    SELECT project_id, COUNT(DISTINCT thread_id) AS threads_active
                    FROM fact_thread_usage_daily
                    GROUP BY project_id
                ) t ON t.project_id = p.project_id
                GROUP BY p.project_id, p.project_name, p.cwd_normalized, t.threads_active
                ORDER BY estimated_cost DESC
                """
            ).fetchall()
        else:
            rows = con.execute(
                """
                WITH active_threads AS (
                  SELECT thread_id
                  FROM fact_thread_usage_daily
                  GROUP BY thread_id
                  HAVING SUM(COALESCE(message_events, 0)) > 0
                     OR SUM(COALESCE(chat_turn_events, 0)) > 0
                ),
                filtered_usage AS (
                  SELECT u.*
                  FROM fact_thread_usage_daily u
                  JOIN active_threads a ON a.thread_id = u.thread_id
                )
                SELECT p.project_id, p.project_name, p.cwd_normalized,
                       COALESCE(SUM(u.tokens_total), 0) AS tokens_total,
                       COALESCE(SUM(u.message_events), 0) AS log_events_total,
                       COALESCE(SUM(u.chat_turn_events), 0) AS chat_turn_events_total,
                       COALESCE(SUM(c.estimated_cost_usd), 0) AS estimated_cost,
                       COALESCE(SUM(c.reported_cost_usd), 0) AS reported_cost,
                       COALESCE(COUNT(DISTINCT u.thread_id), 0) AS threads_active,
                       CASE WHEN SUM(u.message_events) = 0 THEN 0
                            ELSE CAST(SUM(u.error_events) AS DOUBLE) / CAST(SUM(u.message_events) AS DOUBLE)
                       END AS error_rate
                FROM dim_project p
                LEFT JOIN filtered_usage u ON u.project_id = p.project_id
                LEFT JOIN fact_thread_cost_daily c ON c.thread_id = u.thread_id AND c.date = u.date
                GROUP BY p.project_id, p.project_name, p.cwd_normalized
                ORDER BY estimated_cost DESC
                """
            ).fetchall()

    worktrees = [
        {
            "project_id": r[0],
            "project_name": r[1],
            "cwd_normalized": r[2],
            "tokens_total": float(r[3] or 0),
            "log_events_total": int(r[4] or 0),
            "chat_turn_events_total": int(r[5] or 0),
            "estimated_cost_usd": float(r[6] or 0),
            "reported_cost_usd": float(r[7] or 0),
            "threads_active": int(r[8] or 0),
            "error_rate": float(r[9] or 0),
        }
        for r in rows
    ]

    grouped: dict[str, dict] = {}
    for item in worktrees:
        name = item["project_name"] or "unknown"
        entry = grouped.get(name)
        if not entry:
            grouped[name] = {
                "project_name": name,
                "tokens_total": 0.0,
                "log_events_total": 0,
                "chat_turn_events_total": 0,
                "estimated_cost_usd": 0.0,
                "reported_cost_usd": 0.0,
                "threads_active": 0,
                "error_rate": 0.0,
                "worktrees": [],
            }
            entry = grouped[name]

        entry["tokens_total"] += item["tokens_total"]
        entry["log_events_total"] += item["log_events_total"]
        entry["chat_turn_events_total"] += item["chat_turn_events_total"]
        entry["estimated_cost_usd"] += item["estimated_cost_usd"]
        entry["reported_cost_usd"] += item["reported_cost_usd"]
        entry["threads_active"] += item["threads_active"]
        entry["worktrees"].append(item)

    for entry in grouped.values():
        log_events = entry["log_events_total"]
        if log_events > 0:
            weighted_error = 0.0
            for tree in entry["worktrees"]:
                weighted_error += float(tree["error_rate"] or 0) * float(tree["log_events_total"] or 0)
            entry["error_rate"] = weighted_error / float(log_events)
        else:
            entry["error_rate"] = 0.0

        entry["worktrees"].sort(key=lambda tree: tree["estimated_cost_usd"], reverse=True)

    items = sorted(grouped.values(), key=lambda row: row["estimated_cost_usd"], reverse=True)
    total = len(items)
    paged_items = items[offset: offset + limit]
    return {"total": total, "limit": limit, "offset": offset, "items": paged_items}


def _project_worktree_rollups(project_name: str):
    with get_connection() as con:
        return con.execute(
            """
            SELECT p.project_id, p.project_name, p.cwd_normalized,
                   COALESCE(SUM(r.tokens_total), 0) AS tokens_total,
                   COALESCE(SUM(r.log_events_total), 0) AS log_events_total,
                   COALESCE(SUM(r.chat_turn_events_total), 0) AS chat_turn_events_total,
                   COALESCE(SUM(r.estimated_cost_usd), 0) AS estimated_cost,
                   COALESCE(SUM(r.reported_cost_usd), 0) AS reported_cost,
                   COALESCE(t.threads_active, 0) AS threads_active,
                   COALESCE(AVG(r.error_rate), 0) AS error_rate
            FROM dim_project p
            LEFT JOIN fact_project_rollup_daily r ON r.project_id = p.project_id
            LEFT JOIN (
                SELECT project_id, COUNT(DISTINCT thread_id) AS threads_active
                FROM fact_thread_usage_daily
                GROUP BY project_id
            ) t ON t.project_id = p.project_id
            WHERE p.project_name = ?
            GROUP BY p.project_id, p.project_name, p.cwd_normalized, t.threads_active
            ORDER BY estimated_cost DESC
            """,
            [project_name],
        ).fetchall()


def _project_worktree_rollups_filtered(project_name: str):
    with get_connection() as con:
        return con.execute(
            """
            WITH active_threads AS (
              SELECT thread_id
              FROM fact_thread_usage_daily
              GROUP BY thread_id
              HAVING SUM(COALESCE(message_events, 0)) > 0
                 OR SUM(COALESCE(chat_turn_events, 0)) > 0
            ),
            filtered_usage AS (
              SELECT u.*
              FROM fact_thread_usage_daily u
              JOIN active_threads a ON a.thread_id = u.thread_id
            )
            SELECT p.project_id, p.project_name, p.cwd_normalized,
                   COALESCE(SUM(u.tokens_total), 0) AS tokens_total,
                   COALESCE(SUM(u.message_events), 0) AS log_events_total,
                   COALESCE(SUM(u.chat_turn_events), 0) AS chat_turn_events_total,
                   COALESCE(SUM(c.estimated_cost_usd), 0) AS estimated_cost,
                   COALESCE(SUM(c.reported_cost_usd), 0) AS reported_cost,
                   COALESCE(COUNT(DISTINCT u.thread_id), 0) AS threads_active,
                   CASE WHEN SUM(u.message_events) = 0 THEN 0
                        ELSE CAST(SUM(u.error_events) AS DOUBLE) / CAST(SUM(u.message_events) AS DOUBLE)
                   END AS error_rate
            FROM dim_project p
            LEFT JOIN filtered_usage u ON u.project_id = p.project_id
            LEFT JOIN fact_thread_cost_daily c ON c.thread_id = u.thread_id AND c.date = u.date
            WHERE p.project_name = ?
            GROUP BY p.project_id, p.project_name, p.cwd_normalized
            ORDER BY estimated_cost DESC
            """,
            [project_name],
        ).fetchall()


def _project_worktree_series(
    project_ids: list[str],
    from_date: Optional[date],
    to_date: Optional[date],
    include_silent: bool,
) -> dict:
    if not project_ids:
        return {
            "tokens": {"total": [], "by_worktree": {}},
            "estimated_cost": {"total": [], "by_worktree": {}},
        }

    placeholders = ",".join(["?"] * len(project_ids))
    params: list = [*project_ids]
    filters = [f"project_id IN ({placeholders})"]
    if from_date:
        filters.append("date >= ?")
        params.append(from_date)
    if to_date:
        filters.append("date <= ?")
        params.append(to_date)

    if include_silent:
        with get_connection() as con:
            rows = con.execute(
                f"""
                SELECT date, project_id,
                       SUM(tokens_total) AS tokens_total,
                       SUM(estimated_cost_usd) AS estimated_cost
                FROM fact_project_rollup_daily
                WHERE {' AND '.join(filters)}
                GROUP BY 1,2
                ORDER BY 1
                """,
                params,
            ).fetchall()
    else:
        filters = [f"u.project_id IN ({placeholders})"]
        params = [*project_ids]
        if from_date:
            filters.append("u.date >= ?")
            params.append(from_date)
        if to_date:
            filters.append("u.date <= ?")
            params.append(to_date)

        with get_connection() as con:
            rows = con.execute(
                f"""
                WITH active_threads AS (
                  SELECT thread_id
                  FROM fact_thread_usage_daily
                  GROUP BY thread_id
                  HAVING SUM(COALESCE(message_events, 0)) > 0
                     OR SUM(COALESCE(chat_turn_events, 0)) > 0
                )
                SELECT u.date, u.project_id,
                       SUM(u.tokens_total) AS tokens_total,
                       SUM(COALESCE(c.estimated_cost_usd, 0)) AS estimated_cost
                FROM fact_thread_usage_daily u
                JOIN active_threads a ON a.thread_id = u.thread_id
                LEFT JOIN fact_thread_cost_daily c ON c.thread_id = u.thread_id AND c.date = u.date
                WHERE {' AND '.join(filters)}
                GROUP BY 1,2
                ORDER BY 1
                """,
                params,
            ).fetchall()

    tokens_by_worktree: dict[str, list[dict]] = {pid: [] for pid in project_ids}
    cost_by_worktree: dict[str, list[dict]] = {pid: [] for pid in project_ids}
    total_tokens: dict[str, float] = {}
    total_cost: dict[str, float] = {}

    for row in rows:
        bucket = str(row[0])
        pid = str(row[1])
        tokens = float(row[2] or 0)
        cost = float(row[3] or 0)

        tokens_by_worktree.setdefault(pid, []).append({"bucket": bucket, "value": tokens})
        cost_by_worktree.setdefault(pid, []).append({"bucket": bucket, "value": cost})

        total_tokens[bucket] = total_tokens.get(bucket, 0.0) + tokens
        total_cost[bucket] = total_cost.get(bucket, 0.0) + cost

    total_tokens_points = [{"bucket": bucket, "value": total_tokens[bucket]} for bucket in sorted(total_tokens)]
    total_cost_points = [{"bucket": bucket, "value": total_cost[bucket]} for bucket in sorted(total_cost)]

    return {
        "tokens": {"total": total_tokens_points, "by_worktree": tokens_by_worktree},
        "estimated_cost": {"total": total_cost_points, "by_worktree": cost_by_worktree},
    }


@router.get("/projects/{project_id}/threads")
def project_threads(
    project_id: str,
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    sort: Literal["cost", "tokens", "updated"] = "cost",
    include_silent: bool = Query(True, alias="include_silent"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    ensure_db()

    order = {"cost": "cost DESC", "tokens": "tokens DESC", "updated": "updated_at DESC"}[sort]

    filters = ["t.project_id = ?"]
    params: list = [project_id]
    if from_date:
        filters.append("u.date >= ?")
        params.append(from_date)
    if to_date:
        filters.append("u.date <= ?")
        params.append(to_date)

    with get_connection() as con:
        if include_silent:
            total = con.execute(
                f"""
                SELECT COUNT(*)
                FROM (
                  SELECT t.thread_id
                  FROM dim_thread t
                  LEFT JOIN fact_thread_usage_daily u ON u.thread_id = t.thread_id
                  LEFT JOIN fact_thread_cost_daily c ON c.thread_id = t.thread_id AND c.date = u.date
                  WHERE {' AND '.join(filters)}
                  GROUP BY 1
                ) grouped
                """,
                params,
            ).fetchone()[0]
            rows = con.execute(
                f"""
                SELECT t.thread_id, p.cwd_normalized AS session_directory, t.title_redacted, t.updated_at,
                       SUM(u.tokens_total) AS tokens,
                       SUM(c.estimated_cost_usd) AS cost,
                       MAX(c.cost_confidence) AS cost_confidence,
                       MAX(t.model) AS model
                FROM dim_thread t
                LEFT JOIN dim_project p ON p.project_id = t.project_id
                LEFT JOIN fact_thread_usage_daily u ON u.thread_id = t.thread_id
                LEFT JOIN fact_thread_cost_daily c ON c.thread_id = t.thread_id AND c.date = u.date
                WHERE {' AND '.join(filters)}
                GROUP BY 1,2,3,4
                ORDER BY {order}
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        else:
            total = con.execute(
                f"""
                WITH active_threads AS (
                  SELECT thread_id
                  FROM fact_thread_usage_daily
                  GROUP BY thread_id
                  HAVING SUM(COALESCE(message_events, 0)) > 0
                     OR SUM(COALESCE(chat_turn_events, 0)) > 0
                )
                SELECT COUNT(*)
                FROM (
                  SELECT t.thread_id
                  FROM dim_thread t
                  JOIN active_threads a ON a.thread_id = t.thread_id
                  LEFT JOIN fact_thread_usage_daily u ON u.thread_id = t.thread_id
                  LEFT JOIN fact_thread_cost_daily c ON c.thread_id = t.thread_id AND c.date = u.date
                  WHERE {' AND '.join(filters)}
                  GROUP BY 1
                ) grouped
                """,
                params,
            ).fetchone()[0]
            rows = con.execute(
                f"""
                WITH active_threads AS (
                  SELECT thread_id
                  FROM fact_thread_usage_daily
                  GROUP BY thread_id
                  HAVING SUM(COALESCE(message_events, 0)) > 0
                     OR SUM(COALESCE(chat_turn_events, 0)) > 0
                )
                SELECT t.thread_id, p.cwd_normalized AS session_directory, t.title_redacted, t.updated_at,
                       SUM(u.tokens_total) AS tokens,
                       SUM(c.estimated_cost_usd) AS cost,
                       MAX(c.cost_confidence) AS cost_confidence,
                       MAX(t.model) AS model
                FROM dim_thread t
                JOIN active_threads a ON a.thread_id = t.thread_id
                LEFT JOIN dim_project p ON p.project_id = t.project_id
                LEFT JOIN fact_thread_usage_daily u ON u.thread_id = t.thread_id
                LEFT JOIN fact_thread_cost_daily c ON c.thread_id = t.thread_id AND c.date = u.date
                WHERE {' AND '.join(filters)}
                GROUP BY 1,2,3,4
                ORDER BY {order}
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()

    payload = {
        "total": int(total or 0),
        "limit": limit,
        "offset": offset,
        "items": [],
    }
    thread_ids = [str(r[0]) for r in rows]
    session_dirs = read_latest_session_cwd_map(settings.codex_home, thread_ids=thread_ids)
    payload["items"] = [
        {
            "thread_id": r[0],
            "session_directory": session_dirs.get(str(r[0]), r[1]),
            "title_redacted": r[2],
            "updated_at": str(r[3]),
            "tokens_total": float(r[4] or 0),
            "cost_usd": float(r[5] or 0),
            "cost_confidence": r[6] or "estimated",
            "model": r[7],
        }
        for r in rows
    ]
    return payload


@router.get("/threads")
def threads(
    project: Optional[str] = None,
    project_name: Optional[str] = None,
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    min_tokens: Optional[float] = None,
    max_tokens: Optional[float] = None,
    min_turns: Optional[int] = None,
    max_turns: Optional[int] = None,
    sort: Literal["cost", "tokens", "turns", "updated", "created", "project"] = "updated",
    direction: Literal["asc", "desc"] = "desc",
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    include_silent: bool = Query(True, alias="include_silent"),
) -> dict:
    ensure_db()

    if project and project_name:
        raise HTTPException(status_code=400, detail="Use either 'project' or 'project_name', not both")

    order_field = {
        "cost": "cost_usd",
        "tokens": "tokens_total",
        "turns": "chat_turn_events_total",
        "updated": "updated_at",
        "created": "created_at",
        "project": "project_name",
    }[sort]
    order_direction = "ASC" if direction == "asc" else "DESC"

    where_filters = ["1=1"]
    params: list = []
    if project:
        where_filters.append("t.project_id = ?")
        params.append(project)
    if project_name:
        where_filters.append("LOWER(COALESCE(p.project_name, '')) = LOWER(?)")
        params.append(project_name)
    if from_date:
        where_filters.append("CAST(t.updated_at AS DATE) >= ?")
        params.append(from_date)
    if to_date:
        where_filters.append("CAST(t.updated_at AS DATE) <= ?")
        params.append(to_date)

    having_filters = ["1=1"]
    if min_tokens is not None:
        having_filters.append("tokens_total >= ?")
        params.append(min_tokens)
    if max_tokens is not None:
        having_filters.append("tokens_total <= ?")
        params.append(max_tokens)
    if min_turns is not None:
        having_filters.append("chat_turn_events_total >= ?")
        params.append(min_turns)
    if max_turns is not None:
        having_filters.append("chat_turn_events_total <= ?")
        params.append(max_turns)

    source_sql = (
        "JOIN active_threads a ON a.thread_id = t.thread_id"
        if not include_silent
        else ""
    )

    cte = f"""
        WITH active_threads AS (
          SELECT thread_id
          FROM fact_thread_usage_daily
          GROUP BY thread_id
          HAVING SUM(COALESCE(message_events, 0)) > 0
             OR SUM(COALESCE(chat_turn_events, 0)) > 0
        ),
        thread_rollup AS (
          SELECT t.thread_id,
                 t.project_id,
                 COALESCE(p.project_name, 'unknown') AS project_name,
                 p.cwd_normalized AS session_directory,
                 t.title_redacted,
                 t.created_at,
                 t.updated_at,
                 COALESCE(SUM(u.tokens_total), 0) AS tokens_total,
                 COALESCE(SUM(u.chat_turn_events), 0) AS chat_turn_events_total,
                 COALESCE(SUM(c.estimated_cost_usd), 0) AS cost_usd,
                 COALESCE(MAX(c.cost_confidence), 'estimated') AS cost_confidence,
                 MAX(t.model) AS model
          FROM dim_thread t
          {source_sql}
          LEFT JOIN dim_project p ON p.project_id = t.project_id
          LEFT JOIN fact_thread_usage_daily u ON u.thread_id = t.thread_id
          LEFT JOIN fact_thread_cost_daily c ON c.thread_id = t.thread_id AND c.date = u.date
          WHERE {' AND '.join(where_filters)}
          GROUP BY t.thread_id, t.project_id, p.project_name, p.cwd_normalized, t.title_redacted, t.created_at, t.updated_at
          HAVING {' AND '.join(having_filters)}
        )
    """

    with get_connection() as con:
        total_row = con.execute(
            f"""
            {cte}
            SELECT COUNT(*) AS total
            FROM thread_rollup
            """,
            params,
        ).fetchone()

        rows = con.execute(
            f"""
            {cte}
            SELECT thread_id,
                   project_id,
                   project_name,
                   session_directory,
                   title_redacted,
                   created_at,
                   updated_at,
                   tokens_total,
                   chat_turn_events_total,
                   cost_usd,
                   cost_confidence,
                   model
            FROM thread_rollup
            ORDER BY {order_field} {order_direction}, thread_id ASC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

    payload = {
        "total": int(total_row[0] or 0),
        "limit": limit,
        "offset": offset,
        "items": [],
    }
    thread_ids = [str(r[0]) for r in rows]
    session_dirs = read_latest_session_cwd_map(settings.codex_home, thread_ids=thread_ids)
    payload["items"] = [
        {
            "thread_id": r[0],
            "project_id": r[1],
            "project_name": r[2],
            "session_directory": session_dirs.get(str(r[0]), r[3]),
            "title_redacted": r[4],
            "created_at": str(r[5]),
            "updated_at": str(r[6]),
            "tokens_total": float(r[7] or 0),
            "chat_turn_events_total": int(r[8] or 0),
            "cost_usd": float(r[9] or 0),
            "cost_confidence": r[10] or "estimated",
            "model": r[11],
        }
        for r in rows
    ]
    return payload


@router.get("/search/messages")
def search_messages(
    q: str = Query(..., min_length=2),
    project: Optional[str] = None,
    project_name: Optional[str] = None,
    role: Optional[Literal["user", "assistant"]] = None,
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    include_silent: bool = Query(True, alias="include_silent"),
    min_score: float = Query(0.2, ge=0.0, le=1.0),
    sort: Literal["score", "timestamp"] = "score",
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict:
    ensure_db()

    if project and project_name:
        raise HTTPException(status_code=400, detail="Use either 'project' or 'project_name', not both")

    query_normalized = normalize_search_text(q or "")
    if len(query_normalized) < 2:
        raise HTTPException(status_code=400, detail="Query must contain at least 2 searchable characters")
    query_tokens = TOKEN_RE.findall(query_normalized)
    query_stems = {token for token in stem_search_text(query_normalized).split() if token}
    if not query_tokens:
        raise HTTPException(status_code=400, detail="Query must contain alphanumeric text")

    filters = ["1=1"]
    params: list = []
    if project:
        filters.append("m.project_id = ?")
        params.append(project)
    if project_name:
        filters.append("LOWER(m.project_name) = LOWER(?)")
        params.append(project_name)
    if role:
        filters.append("m.role = ?")
        params.append(role)
    if from_date:
        filters.append("CAST(m.message_timestamp AS DATE) >= ?")
        params.append(from_date)
    if to_date:
        filters.append("CAST(m.message_timestamp AS DATE) <= ?")
        params.append(to_date)

    lexical_filters = []
    lexical_params: list[str] = []
    for token in query_tokens:
        lexical_filters.append("m.text_normalized LIKE ?")
        lexical_params.append(f"%{token}%")
    for stem in sorted(query_stems):
        lexical_filters.append("m.text_stemmed LIKE ?")
        lexical_params.append(f"%{stem}%")
    if not lexical_filters:
        raise HTTPException(status_code=400, detail="Query must contain alphanumeric text")

    lexical_expr = "(" + " OR ".join(lexical_filters) + ")"
    cte = ""
    join_sql = ""
    if not include_silent:
        cte = """
            WITH active_threads AS (
              SELECT thread_id
              FROM fact_thread_usage_daily
              GROUP BY thread_id
              HAVING SUM(COALESCE(message_events, 0)) > 0
                 OR SUM(COALESCE(chat_turn_events, 0)) > 0
            )
        """
        join_sql = "JOIN active_threads a ON a.thread_id = m.thread_id"

    with get_connection() as con:
        prefilter_total = int(
            con.execute(
                f"""
                {cte}
                SELECT COUNT(*)
                FROM fact_thread_messages m
                {join_sql}
                WHERE {' AND '.join(filters)} AND {lexical_expr}
                """,
                [*params, *lexical_params],
            ).fetchone()[0]
            or 0
        )

        if prefilter_total > 0:
            rows = con.execute(
                f"""
                {cte}
                SELECT
                  m.thread_id,
                  m.project_id,
                  m.project_name,
                  m.session_directory,
                  m.message_timestamp,
                  m.role,
                  m.text_unredacted,
                  m.text_normalized,
                  m.text_stemmed
                FROM fact_thread_messages m
                {join_sql}
                WHERE {' AND '.join(filters)} AND {lexical_expr}
                ORDER BY m.message_timestamp DESC, m.thread_id ASC
                LIMIT ?
                """,
                [*params, *lexical_params, SEARCH_PREFILTER_CAP],
            ).fetchall()
        else:
            # Fallback for typo-only queries that have no direct lexical anchor.
            rows = con.execute(
                f"""
                {cte}
                SELECT
                  m.thread_id,
                  m.project_id,
                  m.project_name,
                  m.session_directory,
                  m.message_timestamp,
                  m.role,
                  m.text_unredacted,
                  m.text_normalized,
                  m.text_stemmed
                FROM fact_thread_messages m
                {join_sql}
                WHERE {' AND '.join(filters)}
                ORDER BY m.message_timestamp DESC, m.thread_id ASC
                LIMIT ?
                """,
                [*params, SEARCH_FUZZY_FALLBACK_CAP],
            ).fetchall()

    scored: list[dict] = []
    for row in rows:
        score = _fuzzy_score(query_tokens, query_stems, row[7] or "", row[8] or "")
        if score < min_score:
            continue
        snippet, ranges = _build_snippet_and_ranges(row[6] or "", query_tokens)
        scored.append(
            {
                "thread_id": row[0],
                "project_id": row[1],
                "project_name": row[2],
                "session_directory": row[3],
                "message_timestamp": str(row[4]),
                "role": row[5],
                "snippet": snippet,
                "match_ranges": ranges,
                "score": round(float(score), 6),
            }
        )

    if sort == "timestamp":
        scored.sort(
            key=lambda item: (
                item["message_timestamp"],
                item["score"],
                item["thread_id"],
            ),
            reverse=True,
        )
    else:
        scored.sort(
            key=lambda item: (
                item["score"],
                item["message_timestamp"],
                item["thread_id"],
            ),
            reverse=True,
        )

    post_score_total = len(scored)
    print(
        "search_messages stats:",
        {
            "query": query_normalized,
            "prefilter_total": prefilter_total,
            "prefilter_scanned": len(rows),
            "fallback_scan_used": prefilter_total == 0,
            "post_score_total": post_score_total,
            "returned_count": len(scored[offset : offset + limit]),
            "limit": limit,
            "offset": offset,
            "sort": sort,
            "min_score": min_score,
        },
    )
    total = post_score_total
    paged = scored[offset : offset + limit]
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": paged,
    }


@router.get("/projects/{project_id}/worktrees")
def project_worktrees(
    project_id: str,
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    include_silent: bool = Query(True, alias="include_silent"),
) -> dict:
    ensure_db()

    with get_connection() as con:
        project_name_row = con.execute(
            "SELECT project_name FROM dim_project WHERE project_id = ?",
            [project_id],
        ).fetchone()
        if not project_name_row:
            raise HTTPException(status_code=404, detail="Project not found")
        project_name = project_name_row[0] or "unknown"

    if include_silent:
        worktree_rows = _project_worktree_rollups(project_name)
    else:
        worktree_rows = _project_worktree_rollups_filtered(project_name)

    worktrees = [
        {
            "project_id": r[0],
            "project_name": r[1],
            "cwd_normalized": r[2],
            "tokens_total": float(r[3] or 0),
            "log_events_total": int(r[4] or 0),
            "chat_turn_events_total": int(r[5] or 0),
            "estimated_cost_usd": float(r[6] or 0),
            "reported_cost_usd": float(r[7] or 0),
            "threads_active": int(r[8] or 0),
            "error_rate": float(r[9] or 0),
        }
        for r in worktree_rows
    ]

    series = _project_worktree_series(
        project_ids=[row["project_id"] for row in worktrees],
        from_date=from_date,
        to_date=to_date,
        include_silent=include_silent,
    )

    return {
        "project_id": project_id,
        "project_name": project_name,
        "worktrees": worktrees,
        "series": series,
    }


@router.get("/threads/{thread_id}")
def thread_detail(
    thread_id: str,
    request: Request,
    include_silent: bool = Query(True, alias="include_silent"),
    include_unredacted: bool = Query(False, alias="include_unredacted"),
):
    ensure_db()
    can_view_unredacted = settings.unredacted_viewing_enabled and _is_local_request(request)
    if include_unredacted and not can_view_unredacted:
        raise HTTPException(status_code=403, detail="Unredacted transcript viewing is disabled")

    with get_connection() as con:
        if not include_silent:
            active = con.execute(
                """
                SELECT 1
                FROM fact_thread_usage_daily
                WHERE thread_id = ?
                GROUP BY thread_id
                HAVING SUM(COALESCE(message_events, 0)) > 0
                   OR SUM(COALESCE(chat_turn_events, 0)) > 0
                """,
                [thread_id],
            ).fetchone()
            if not active:
                raise HTTPException(status_code=404, detail="Thread filtered by settings")
    token_usage = read_thread_token_usage_from_rollout(settings.codex_home, thread_id)
    chat_turn_breakdown = read_thread_chat_turn_breakdown(settings.codex_home, thread_id)
    transcript = read_thread_transcript_redacted(
        settings.codex_home,
        thread_id,
        include_unredacted=include_unredacted,
    )
    latest_session_dir = read_latest_session_cwd_map(settings.codex_home, thread_ids=[thread_id]).get(thread_id)
    with get_connection() as con:
        meta = con.execute(
            """
            SELECT t.thread_id, t.project_id, p.project_name, p.cwd_normalized, t.title_redacted, t.source, t.model_provider, t.model, t.reasoning_effort,
                   t.created_at, t.updated_at, t.archived, t.cli_version
            FROM dim_thread t
            LEFT JOIN dim_project p ON p.project_id = t.project_id
            WHERE thread_id = ?
            """,
            [thread_id],
        ).fetchone()

        if not meta:
            raise HTTPException(status_code=404, detail="Thread not found")

        ts = con.execute(
            """
            SELECT u.date,
                   u.tokens_total,
                   u.message_events,
                     u.chat_turn_events,
                   u.error_events,
                   u.warn_events,
                   c.estimated_cost_usd,
                   c.reported_cost_usd,
                   c.cost_confidence,
                   c.pricing_snapshot_id
            FROM fact_thread_usage_daily u
            LEFT JOIN fact_thread_cost_daily c ON c.thread_id = u.thread_id AND c.date = u.date
            WHERE u.thread_id = ?
            ORDER BY u.date
            """,
            [thread_id],
        ).fetchall()

    return {
        "thread": {
            "thread_id": meta[0],
            "project_id": meta[1],
            "project_name": meta[2],
            "session_directory": latest_session_dir or meta[3],
            "title_redacted": meta[4],
            "source": meta[5],
            "model_provider": meta[6],
            "model": meta[7],
            "reasoning_effort": meta[8],
            "created_at": str(meta[9]),
            "updated_at": str(meta[10]),
            "archived": bool(meta[11]),
            "cli_version": meta[12],
            "token_usage": token_usage,
            "chat_turn_breakdown": chat_turn_breakdown,
            "transcript": transcript,
            "can_view_unredacted": can_view_unredacted,
            "transcript_mode": "unredacted" if include_unredacted else "redacted",
        },
        "timeline": [
            {
                "date": str(r[0]),
                "tokens_total": float(r[1] or 0),
                "message_events": int(r[2] or 0),
                "chat_turn_events": int(r[3] or 0),
                "error_events": int(r[4] or 0),
                "warn_events": int(r[5] or 0),
                "estimated_cost_usd": float(r[6] or 0),
                "reported_cost_usd": float(r[7] or 0),
                "cost_confidence": r[8] or "estimated",
                "pricing_snapshot_id": r[9],
            }
            for r in ts
        ],
    }


def _text_excerpt(text: str, max_len: int = 180) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 1] + "…"


def _is_question_like(text: str) -> bool:
    value = (text or "").strip()
    if not value:
        return False
    if "?" in value:
        return True
    lower = value.lower()
    return lower.startswith(("could you", "can you", "would you", "should we", "do you want"))


def _workflow_diagnostics_from_transcript(transcript: dict | None) -> dict:
    items = (transcript or {}).get("items") or []
    assistant_question_streak = 0
    last_assistant_message_is_question = False
    question_samples: list[str] = []
    tool_signal_samples: list[str] = []
    apply_patch_samples: list[str] = []

    for item in items:
        text = item.get("text_redacted") if isinstance(item, dict) else ""
        if not isinstance(text, str):
            continue
        if TOOL_SIGNAL_RE.search(text):
            if len(tool_signal_samples) < 3:
                tool_signal_samples.append(_text_excerpt(text))
        if APPLY_PATCH_SIGNAL_RE.search(text):
            if len(apply_patch_samples) < 3:
                apply_patch_samples.append(_text_excerpt(text))

    for item in reversed(items):
        role = (item.get("role") if isinstance(item, dict) else "") or ""
        text = item.get("text_redacted") if isinstance(item, dict) else ""
        if not isinstance(text, str):
            continue
        if role == "assistant":
            last_assistant_message_is_question = _is_question_like(text)
            break

    for item in reversed(items):
        role = (item.get("role") if isinstance(item, dict) else "") or ""
        text = item.get("text_redacted") if isinstance(item, dict) else ""
        if not isinstance(text, str):
            continue
        if role != "assistant":
            if assistant_question_streak > 0:
                break
            continue
        if _is_question_like(text):
            assistant_question_streak += 1
            if len(question_samples) < 3:
                question_samples.append(_text_excerpt(text))
        else:
            break

    has_tool_execution_signal = bool(tool_signal_samples)
    has_apply_patch_signal = bool(apply_patch_samples)

    if assistant_question_streak >= 2 and not has_tool_execution_signal:
        classification = "stalled_question_loop"
    elif last_assistant_message_is_question and not has_tool_execution_signal:
        classification = "question_heavy_no_tools"
    else:
        classification = "healthy_or_unknown"

    return {
        "classification": classification,
        "assistant_question_streak": assistant_question_streak,
        "last_assistant_message_is_question": last_assistant_message_is_question,
        "has_tool_execution_signal": has_tool_execution_signal,
        "has_apply_patch_signal": has_apply_patch_signal,
        "evidence": {
            "question_samples": question_samples,
            "tool_signal_samples": tool_signal_samples,
            "apply_patch_samples": apply_patch_samples,
        },
    }


@router.get("/diagnostics/workflow/stalled-threads")
def diagnostics_workflow_stalled_threads(
    project: Optional[str] = None,
    project_name: Optional[str] = None,
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    include_silent: bool = Query(True, alias="include_silent"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict:
    base = threads(
        project=project,
        project_name=project_name,
        from_date=from_date,
        to_date=to_date,
        sort="updated",
        direction="desc",
        limit=limit,
        offset=offset,
        include_silent=include_silent,
    )

    diagnostic_items = []
    for row in base["items"]:
        transcript = read_thread_transcript_redacted(
            settings.codex_home,
            row["thread_id"],
            include_unredacted=False,
        )
        diagnostics = _workflow_diagnostics_from_transcript(transcript)
        diagnostic_items.append(
            {
                "thread_id": row["thread_id"],
                "project_id": row["project_id"],
                "project_name": row["project_name"],
                "title_redacted": row["title_redacted"],
                "updated_at": row["updated_at"],
                **diagnostics,
            }
        )

    return {
        "total": base["total"],
        "limit": base["limit"],
        "offset": base["offset"],
        "items": diagnostic_items,
    }


@router.get("/models/mix")
def model_mix(
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    project: Optional[str] = None,
):
    ensure_db()
    filters = ["1=1"]
    params: list = []
    if from_date:
        filters.append("u.date >= ?")
        params.append(from_date)
    if to_date:
        filters.append("u.date <= ?")
        params.append(to_date)
    if project:
        filters.append("t.project_id = ?")
        params.append(project)

    with get_connection() as con:
        rows = con.execute(
            f"""
            SELECT t.model_provider, t.model, t.reasoning_effort,
                   SUM(u.tokens_total) AS tokens_total,
                   SUM(c.estimated_cost_usd) AS estimated_cost
            FROM dim_thread t
            JOIN fact_thread_usage_daily u ON u.thread_id = t.thread_id
            LEFT JOIN fact_thread_cost_daily c ON c.thread_id = t.thread_id AND c.date = u.date
            WHERE {' AND '.join(filters)}
            GROUP BY 1,2,3
            ORDER BY estimated_cost DESC
            """,
            params,
        ).fetchall()

    return {
        "items": [
            {
                "model_provider": r[0],
                "model": r[1],
                "reasoning_effort": r[2],
                "tokens_total": float(r[3] or 0),
                "estimated_cost_usd": float(r[4] or 0),
            }
            for r in rows
        ]
    }


@router.post("/billing/import")
async def billing_import(file: UploadFile = File(...), source: str = "openai_billing_export"):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing file")
    data = await file.read()
    import_id = pipeline_service.import_billing_csv(data, source=source)
    return {"import_id": import_id, "status": "success"}


@router.get("/pricing/snapshots")
def pricing_snapshots():
    ensure_db()
    with get_connection() as con:
        rows = con.execute(
            """
            SELECT s.pricing_snapshot_id, s.source_url, s.captured_at, s.effective_from, s.effective_to, s.raw_snapshot_hash,
                   s.source_status, COUNT(m.model) AS model_count
            FROM dim_pricing_snapshot s
            LEFT JOIN fact_model_pricing m ON m.pricing_snapshot_id = s.pricing_snapshot_id
            GROUP BY 1,2,3,4,5,6,7
            ORDER BY s.captured_at DESC
            """
        ).fetchall()

        active = rows[0][0] if rows else None

    return {
        "active_snapshot_id": active,
        "items": [
            {
                "pricing_snapshot_id": r[0],
                "source_url": r[1],
                "captured_at": str(r[2]),
                "effective_from": str(r[3]) if r[3] else None,
                "effective_to": str(r[4]) if r[4] else None,
                "raw_snapshot_hash": r[5],
                "source_status": r[6] or "unknown",
                "model_count": int(r[7] or 0),
            }
            for r in rows
        ],
    }


@router.get("/pricing/snapshots/{snapshot_id}/models")
def pricing_snapshot_models(snapshot_id: str):
    ensure_db()
    with get_connection() as con:
        snapshot = con.execute(
            """
            SELECT pricing_snapshot_id, source_url, captured_at, effective_from, effective_to, raw_snapshot_hash, source_status
            FROM dim_pricing_snapshot
            WHERE pricing_snapshot_id = ?
            """,
            [snapshot_id],
        ).fetchone()
        if not snapshot:
            raise HTTPException(status_code=404, detail="Snapshot not found")

        rows = con.execute(
            """
            SELECT model, input_per_1m, cached_input_per_1m, output_per_1m, notes
            FROM fact_model_pricing
            WHERE pricing_snapshot_id = ?
            ORDER BY model
            """,
            [snapshot_id],
        ).fetchall()

    return {
        "snapshot": {
            "pricing_snapshot_id": snapshot[0],
            "source_url": snapshot[1],
            "captured_at": str(snapshot[2]),
            "effective_from": str(snapshot[3]) if snapshot[3] else None,
            "effective_to": str(snapshot[4]) if snapshot[4] else None,
            "raw_snapshot_hash": snapshot[5],
            "source_status": snapshot[6] or "unknown",
        },
        "items": [
            {
                "model": r[0],
                "input_per_1m": float(r[1]) if r[1] is not None else None,
                "cached_input_per_1m": float(r[2]) if r[2] is not None else None,
                "output_per_1m": float(r[3]) if r[3] is not None else None,
                "notes": r[4] or "",
            }
            for r in rows
        ],
    }


@router.get("/pricing/model-timeline")
def pricing_model_timeline(model: str):
    ensure_db()
    with get_connection() as con:
        rows = con.execute(
            """
            SELECT s.pricing_snapshot_id, s.captured_at, s.effective_from, s.effective_to, s.source_status,
                   m.input_per_1m, m.cached_input_per_1m, m.output_per_1m
            FROM fact_model_pricing m
            JOIN dim_pricing_snapshot s ON s.pricing_snapshot_id = m.pricing_snapshot_id
            WHERE lower(m.model) = lower(?)
            ORDER BY s.captured_at
            """,
            [model],
        ).fetchall()

    return {
        "model": model,
        "items": [
            {
                "pricing_snapshot_id": r[0],
                "captured_at": str(r[1]),
                "effective_from": str(r[2]) if r[2] else None,
                "effective_to": str(r[3]) if r[3] else None,
                "source_status": r[4] or "unknown",
                "input_per_1m": float(r[5]) if r[5] is not None else None,
                "cached_input_per_1m": float(r[6]) if r[6] is not None else None,
                "output_per_1m": float(r[7]) if r[7] is not None else None,
            }
            for r in rows
        ],
    }


@router.post("/pricing/backfill")
def pricing_backfill() -> dict:
    result = pipeline_service.run_cost_backfill()
    return {"status": "success", **result}


@router.get("/pricing/cost-diagnostics")
def pricing_cost_diagnostics() -> dict:
    ensure_db()
    with get_connection() as con:
        summary_row = con.execute(
            """
            SELECT
              COUNT(*) AS rows_total,
              SUM(COALESCE(estimated_cost_usd, 0)) AS estimated_cost_total,
              SUM(CASE WHEN usage_source = 'rollout_daily' THEN COALESCE(estimated_cost_usd, 0) ELSE 0 END) AS rollout_daily_cost,
              SUM(CASE WHEN usage_source = 'rollout_latest' THEN COALESCE(estimated_cost_usd, 0) ELSE 0 END) AS rollout_latest_cost,
              SUM(CASE WHEN usage_source = 'stored_usage' OR usage_source IS NULL THEN COALESCE(estimated_cost_usd, 0) ELSE 0 END) AS stored_usage_cost,
              SUM(CASE WHEN rate_source = 'snapshot_model' THEN COALESCE(estimated_cost_usd, 0) ELSE 0 END) AS snapshot_model_cost,
              SUM(CASE WHEN rate_source = 'latest_model' THEN COALESCE(estimated_cost_usd, 0) ELSE 0 END) AS latest_model_cost,
              SUM(CASE WHEN rate_source = 'default_model' OR rate_source IS NULL THEN COALESCE(estimated_cost_usd, 0) ELSE 0 END) AS default_model_cost
            FROM fact_thread_cost_daily
            """
        ).fetchone()

        usage_rows = con.execute(
            """
            SELECT
              COALESCE(usage_source, 'stored_usage') AS usage_source,
              COUNT(*) AS row_count,
              SUM(COALESCE(estimated_cost_usd, 0)) AS cost_total
            FROM fact_thread_cost_daily
            GROUP BY 1
            ORDER BY cost_total DESC
            """
        ).fetchall()

        rate_rows = con.execute(
            """
            SELECT
              COALESCE(rate_source, 'default_model') AS rate_source,
              COUNT(*) AS row_count,
              SUM(COALESCE(estimated_cost_usd, 0)) AS cost_total
            FROM fact_thread_cost_daily
            GROUP BY 1
            ORDER BY cost_total DESC
            """
        ).fetchall()

        model_rows = con.execute(
            """
            SELECT
              COALESCE(NULLIF(lower(t.model), ''), '(unknown)') AS model,
              COUNT(*) AS row_count,
              SUM(COALESCE(c.estimated_cost_usd, 0)) AS cost_total
            FROM fact_thread_cost_daily c
            LEFT JOIN dim_thread t ON t.thread_id = c.thread_id
            GROUP BY 1
            ORDER BY cost_total DESC
            LIMIT 20
            """
        ).fetchall()

    rows_total = int(summary_row[0] or 0)
    estimated_cost_total = float(summary_row[1] or 0)
    return {
        "summary": {
            "rows_total": rows_total,
            "estimated_cost_total": estimated_cost_total,
            "usage_coverage": {
                "rollout_daily_cost": float(summary_row[2] or 0),
                "rollout_latest_cost": float(summary_row[3] or 0),
                "stored_usage_cost": float(summary_row[4] or 0),
            },
            "rate_coverage": {
                "snapshot_model_cost": float(summary_row[5] or 0),
                "latest_model_cost": float(summary_row[6] or 0),
                "default_model_cost": float(summary_row[7] or 0),
            },
        },
        "usage_sources": [
            {
                "usage_source": r[0],
                "row_count": int(r[1] or 0),
                "cost_total": float(r[2] or 0),
                "cost_share": float((float(r[2] or 0) / estimated_cost_total) if estimated_cost_total else 0),
            }
            for r in usage_rows
        ],
        "rate_sources": [
            {
                "rate_source": r[0],
                "row_count": int(r[1] or 0),
                "cost_total": float(r[2] or 0),
                "cost_share": float((float(r[2] or 0) / estimated_cost_total) if estimated_cost_total else 0),
            }
            for r in rate_rows
        ],
        "top_models": [
            {
                "model": r[0],
                "row_count": int(r[1] or 0),
                "cost_total": float(r[2] or 0),
                "cost_share": float((float(r[2] or 0) / estimated_cost_total) if estimated_cost_total else 0),
            }
            for r in model_rows
        ],
    }
