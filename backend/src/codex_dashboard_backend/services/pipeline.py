from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import date, datetime, timezone
from typing import Any

from duckdb import DuckDBPyConnection

from ..db import ensure_db, get_connection
from ..ingest.local import ThreadMessageRow, ThreadRow, load_local_snapshot
from ..ingest.pricing import fetch_pricing_snapshot


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _upsert_pricing(
    con: DuckDBPyConnection,
    pricing_snapshot_id: str,
    captured_at: datetime,
    raw_hash: str,
    prices: list[Any],
    source_status: str,
) -> None:
    con.execute(
        """
        INSERT INTO dim_pricing_snapshot(pricing_snapshot_id, source_url, captured_at, effective_from, effective_to, raw_snapshot_hash, source_status)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(pricing_snapshot_id) DO UPDATE SET
          source_url=excluded.source_url,
          captured_at=excluded.captured_at,
          effective_from=excluded.effective_from,
          raw_snapshot_hash=excluded.raw_snapshot_hash,
          source_status=excluded.source_status
        """,
        [pricing_snapshot_id, "https://openai.com/api/pricing/", captured_at, captured_at.date(), None, raw_hash, source_status],
    )

    for p in prices:
        con.execute(
            """
            INSERT INTO fact_model_pricing(pricing_snapshot_id, model, input_per_1m, cached_input_per_1m, output_per_1m, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(pricing_snapshot_id, model) DO UPDATE SET
              input_per_1m=excluded.input_per_1m,
              cached_input_per_1m=excluded.cached_input_per_1m,
              output_per_1m=excluded.output_per_1m,
              notes=excluded.notes
            """,
            [pricing_snapshot_id, p.model, p.input_per_1m, p.cached_input_per_1m, p.output_per_1m, p.notes],
        )

    _recompute_snapshot_windows(con, source_status)


def _pricing_fingerprint(con: DuckDBPyConnection, pricing_snapshot_id: str) -> tuple[tuple[str, float, float, float], ...]:
    rows = con.execute(
        """
        SELECT model,
               COALESCE(input_per_1m, 0),
               COALESCE(cached_input_per_1m, 0),
               COALESCE(output_per_1m, 0)
        FROM fact_model_pricing
        WHERE pricing_snapshot_id = ?
        ORDER BY model
        """,
        [pricing_snapshot_id],
    ).fetchall()
    return tuple((str(r[0]), float(r[1]), float(r[2]), float(r[3])) for r in rows)


def _recompute_snapshot_windows(con: DuckDBPyConnection, source_status: str) -> None:
    snapshots = con.execute(
        """
        SELECT pricing_snapshot_id, captured_at
        FROM dim_pricing_snapshot
        WHERE source_status = ?
        ORDER BY captured_at ASC
        """,
        [source_status],
    ).fetchall()
    if not snapshots:
        return

    fingerprints = [
        _pricing_fingerprint(con, str(row[0]))
        for row in snapshots
    ]

    group_start = 0
    current_fp = fingerprints[0]
    for idx in range(1, len(snapshots)):
        if fingerprints[idx] == current_fp:
            continue

        next_start_date = snapshots[idx][1].date()
        for grouped_idx in range(group_start, idx):
            con.execute(
                """
                UPDATE dim_pricing_snapshot
                SET effective_from = ?, effective_to = ?
                WHERE pricing_snapshot_id = ?
                """,
                [snapshots[grouped_idx][1].date(), next_start_date, snapshots[grouped_idx][0]],
            )

        group_start = idx
        current_fp = fingerprints[idx]

    for grouped_idx in range(group_start, len(snapshots)):
        con.execute(
            """
            UPDATE dim_pricing_snapshot
            SET effective_from = ?, effective_to = NULL
            WHERE pricing_snapshot_id = ?
            """,
            [snapshots[grouped_idx][1].date(), snapshots[grouped_idx][0]],
        )


def _upsert_threads(con: DuckDBPyConnection, threads: list[ThreadRow]) -> None:
    projects: dict[str, tuple[str, str, datetime, datetime]] = {}

    for t in threads:
        entry = projects.get(t.project_id)
        if not entry:
            projects[t.project_id] = (t.project_name, t.cwd_normalized, t.created_at, t.updated_at)
        else:
            name, cwd, first_seen, last_seen = entry
            projects[t.project_id] = (name, cwd, min(first_seen, t.created_at), max(last_seen, t.updated_at))

    for project_id, (project_name, cwd_normalized, first_seen, last_seen) in projects.items():
        con.execute(
            """
            INSERT INTO dim_project(project_id, project_name, cwd_normalized, owner_label, first_seen_at, last_seen_at)
            VALUES (?, ?, ?, NULL, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET
              project_name=excluded.project_name,
              cwd_normalized=excluded.cwd_normalized,
              first_seen_at=LEAST(dim_project.first_seen_at, excluded.first_seen_at),
              last_seen_at=GREATEST(dim_project.last_seen_at, excluded.last_seen_at)
            """,
            [project_id, project_name, cwd_normalized, first_seen, last_seen],
        )

    for t in threads:
        con.execute(
            """
            INSERT INTO dim_thread(thread_id, project_id, title_redacted, source, model_provider, model, reasoning_effort, created_at, updated_at, archived, cli_version)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(thread_id) DO UPDATE SET
              project_id=excluded.project_id,
              title_redacted=excluded.title_redacted,
              source=excluded.source,
              model_provider=excluded.model_provider,
              model=excluded.model,
              reasoning_effort=excluded.reasoning_effort,
              created_at=excluded.created_at,
              updated_at=excluded.updated_at,
              archived=excluded.archived,
              cli_version=excluded.cli_version
            """,
            [
                t.thread_id,
                t.project_id,
                t.title_redacted,
                t.source,
                t.model_provider,
                t.model,
                t.reasoning_effort,
                t.created_at,
                t.updated_at,
                t.archived,
                t.cli_version,
            ],
        )


def _upsert_thread_messages(con: DuckDBPyConnection, messages: list[ThreadMessageRow]) -> None:
    for message in messages:
        con.execute(
            """
            INSERT INTO fact_thread_messages(
              message_id, thread_id, project_id, project_name, session_directory, message_timestamp, role,
              text_unredacted, text_normalized, text_stemmed
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(message_id) DO UPDATE SET
              thread_id=excluded.thread_id,
              project_id=excluded.project_id,
              project_name=excluded.project_name,
              session_directory=excluded.session_directory,
              message_timestamp=excluded.message_timestamp,
              role=excluded.role,
              text_unredacted=excluded.text_unredacted,
              text_normalized=excluded.text_normalized,
              text_stemmed=excluded.text_stemmed
            """,
            [
                message.message_id,
                message.thread_id,
                message.project_id,
                message.project_name,
                message.session_directory,
                message.message_timestamp,
                message.role,
                message.text_unredacted,
                message.text_normalized,
                message.text_stemmed,
            ],
        )


def _load_prices(con: DuckDBPyConnection, pricing_snapshot_id: str) -> dict[str, tuple[float, float, float]]:
    rows = con.execute(
        """
        SELECT model, COALESCE(input_per_1m, 0), COALESCE(cached_input_per_1m, 0), COALESCE(output_per_1m, 0)
        FROM fact_model_pricing
        WHERE pricing_snapshot_id = ?
        """,
        [pricing_snapshot_id],
    ).fetchall()
    return {row[0]: (float(row[1]), float(row[2]), float(row[3])) for row in rows}


def _select_pricing_snapshot_for_date(con: DuckDBPyConnection, target_date: date) -> str | None:
    live = con.execute(
        """
        SELECT pricing_snapshot_id
        FROM dim_pricing_snapshot
        WHERE source_status = 'live'
          AND effective_from <= ?
          AND (effective_to IS NULL OR effective_to >= ?)
        ORDER BY captured_at DESC
        LIMIT 1
        """,
        [target_date, target_date],
    ).fetchone()
    if live:
        return live[0]

    fallback = con.execute(
        """
        SELECT pricing_snapshot_id
        FROM dim_pricing_snapshot
        WHERE effective_from <= ?
          AND (effective_to IS NULL OR effective_to >= ?)
        ORDER BY captured_at DESC
        LIMIT 1
        """,
        [target_date, target_date],
    ).fetchone()
    if fallback:
        return fallback[0]

    last = con.execute(
        """
        SELECT pricing_snapshot_id
        FROM dim_pricing_snapshot
        ORDER BY captured_at DESC
        LIMIT 1
        """
    ).fetchone()
    return last[0] if last else None


def _estimate_cost_for_tokens(
    input_rate: float,
    cached_rate: float,
    output_rate: float,
    tokens_total: float,
    usage: dict[str, int] | None,
) -> tuple[float, float, float]:
    if usage:
        total_input_tokens = float(usage.get("input_tokens", 0))
        cached_input_tokens = float(usage.get("cached_input_tokens", 0))
        output_tokens = float(usage.get("output_tokens", 0))
        non_cached_input_tokens = max(total_input_tokens - cached_input_tokens, 0.0)

        estimated_cost = (
            (non_cached_input_tokens / 1_000_000.0 * input_rate)
            + (cached_input_tokens / 1_000_000.0 * cached_rate)
            + (output_tokens / 1_000_000.0 * output_rate)
        )
        return estimated_cost, total_input_tokens, output_tokens

    usage_input_tokens = tokens_total * 0.65
    usage_output_tokens = tokens_total * 0.35
    estimated_cost = (usage_input_tokens / 1_000_000.0 * input_rate) + (usage_output_tokens / 1_000_000.0 * output_rate)
    return estimated_cost, usage_input_tokens, usage_output_tokens


def _resolve_model_rates(
    con: DuckDBPyConnection,
    prices_for_snapshot: dict[str, tuple[float, float, float]],
    model_key: str,
    latest_model_rate_cache: dict[str, tuple[float, float, float]],
) -> tuple[tuple[float, float, float], str]:
    if model_key and model_key in prices_for_snapshot:
        return prices_for_snapshot[model_key], "snapshot_model"

    if model_key and model_key in latest_model_rate_cache:
        return latest_model_rate_cache[model_key], "latest_model"

    if model_key:
        row = con.execute(
            """
            SELECT COALESCE(m.input_per_1m, 0), COALESCE(m.cached_input_per_1m, 0), COALESCE(m.output_per_1m, 0)
            FROM fact_model_pricing m
            JOIN dim_pricing_snapshot s ON s.pricing_snapshot_id = m.pricing_snapshot_id
            WHERE lower(m.model) = ?
            ORDER BY s.captured_at DESC
            LIMIT 1
            """,
            [model_key],
        ).fetchone()
        if row:
            rates = (float(row[0]), float(row[1]), float(row[2]))
            latest_model_rate_cache[model_key] = rates
            return rates, "latest_model"

    return (2.5, 0.25, 15.0), "default_model"


def _rebuild_project_rollups(con: DuckDBPyConnection) -> None:
    con.execute("DROP TABLE IF EXISTS tmp_rollup")
    con.execute(
        """
        CREATE TEMP TABLE tmp_rollup AS
        SELECT
          u.date AS date,
          u.project_id AS project_id,
          SUM(CASE WHEN date_trunc('day', t.created_at) = u.date THEN 1 ELSE 0 END) AS threads_created,
          COUNT(DISTINCT u.thread_id) AS threads_active,
          SUM(u.tokens_total) AS tokens_total,
                    SUM(COALESCE(u.message_events, 0)) AS log_events_total,
                    SUM(COALESCE(u.chat_turn_events, 0)) AS chat_turn_events_total,
          SUM(c.estimated_cost_usd) AS estimated_cost_usd,
          SUM(COALESCE(c.reported_cost_usd, 0)) AS reported_cost_usd,
          CASE WHEN SUM(u.message_events) = 0 THEN 0
               ELSE CAST(SUM(u.error_events) AS DOUBLE) / CAST(SUM(u.message_events) AS DOUBLE)
          END AS error_rate
        FROM fact_thread_usage_daily u
        JOIN dim_thread t ON t.thread_id = u.thread_id
        LEFT JOIN fact_thread_cost_daily c ON c.thread_id = u.thread_id AND c.date = u.date
        GROUP BY 1, 2
        """
    )

    con.execute(
        """
                INSERT INTO fact_project_rollup_daily(date, project_id, threads_created, threads_active, tokens_total, log_events_total, chat_turn_events_total, estimated_cost_usd, reported_cost_usd, error_rate)
                SELECT date, project_id, threads_created, threads_active, tokens_total, log_events_total, chat_turn_events_total, estimated_cost_usd, reported_cost_usd, error_rate
        FROM tmp_rollup
        ON CONFLICT(date, project_id) DO UPDATE SET
          threads_created=excluded.threads_created,
          threads_active=excluded.threads_active,
          tokens_total=excluded.tokens_total,
                    log_events_total=excluded.log_events_total,
                    chat_turn_events_total=excluded.chat_turn_events_total,
          estimated_cost_usd=excluded.estimated_cost_usd,
          reported_cost_usd=excluded.reported_cost_usd,
          error_rate=excluded.error_rate
        """
    )


def _build_usage_and_cost(
    con: DuckDBPyConnection,
    threads: list[ThreadRow],
    log_daily: dict[tuple[str, str], dict],
    chat_turns_daily: dict[tuple[str, str], int],
    prompt_chars_daily: dict[str, int],
    pricing_snapshot_id: str,
    token_usage_by_thread: dict[str, dict[str, int]] | None = None,
    token_usage_daily_by_thread: dict[tuple[str, str], dict[str, int]] | None = None,
    has_logs_source: bool = True,
) -> None:
    price_cache: dict[str, dict[str, tuple[float, float, float]]] = {}
    snapshot_for_date_cache: dict[str, str] = {}
    latest_model_rate_cache: dict[str, tuple[float, float, float]] = {}

    for t in threads:
        usage_date = t.updated_at.date().isoformat()
        log = log_daily.get((usage_date, t.thread_id), {"message_events": 0, "error_events": 0, "warn_events": 0})
        if not has_logs_source:
            log = {"message_events": 0, "error_events": 0, "warn_events": 0}

        usage = token_usage_daily_by_thread.get((usage_date, t.thread_id)) if token_usage_daily_by_thread else None
        if usage is None and token_usage_by_thread:
            usage = token_usage_by_thread.get(t.thread_id)
        chat_turn_events_raw = chat_turns_daily.get((usage_date, t.thread_id))

        selected_snapshot_id = snapshot_for_date_cache.get(usage_date)
        if not selected_snapshot_id:
            selected_snapshot_id = _select_pricing_snapshot_for_date(con, t.updated_at.date()) or pricing_snapshot_id
            snapshot_for_date_cache[usage_date] = selected_snapshot_id

        if selected_snapshot_id not in price_cache:
            price_cache[selected_snapshot_id] = _load_prices(con, selected_snapshot_id)

        model_key = (t.model or "").lower()
        (input_rate, cached_rate, output_rate), rate_source = _resolve_model_rates(
            con,
            price_cache[selected_snapshot_id],
            model_key,
            latest_model_rate_cache,
        )

        usage_source = "rollout_daily"
        if usage is None:
            usage_source = "rollout_latest" if token_usage_by_thread and t.thread_id in token_usage_by_thread else "stored_usage"

        estimated_cost, usage_input_tokens, usage_output_tokens = _estimate_cost_for_tokens(
            input_rate,
            cached_rate,
            output_rate,
            t.tokens_used,
            usage,
        )

        con.execute(
            """
                        INSERT INTO fact_thread_usage_daily(date, thread_id, project_id, tokens_total, input_tokens, output_tokens, prompt_chars_est, message_events, chat_turn_events, error_events, warn_events)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(date, thread_id) DO UPDATE SET
              project_id=excluded.project_id,
              tokens_total=excluded.tokens_total,
              input_tokens=excluded.input_tokens,
              output_tokens=excluded.output_tokens,
              prompt_chars_est=excluded.prompt_chars_est,
              message_events=excluded.message_events,
                                                        chat_turn_events=COALESCE(excluded.chat_turn_events, fact_thread_usage_daily.chat_turn_events),
              error_events=excluded.error_events,
              warn_events=excluded.warn_events
            """,
            [
                usage_date,
                t.thread_id,
                t.project_id,
                t.tokens_used,
                usage_input_tokens,
                usage_output_tokens,
                float(prompt_chars_daily.get(usage_date, 0)),
                log["message_events"],
                chat_turn_events_raw,
                log["error_events"],
                log["warn_events"],
            ],
        )

        con.execute(
            """
                        INSERT INTO fact_thread_cost_daily(date, thread_id, project_id, estimated_cost_usd, reported_cost_usd, cost_confidence, pricing_snapshot_id, usage_source, rate_source, computed_at)
                        VALUES (?, ?, ?, ?, NULL, 'estimated', ?, ?, ?, ?)
            ON CONFLICT(date, thread_id) DO UPDATE SET
              project_id=excluded.project_id,
              estimated_cost_usd=excluded.estimated_cost_usd,
              cost_confidence=excluded.cost_confidence,
                            pricing_snapshot_id=excluded.pricing_snapshot_id,
                            usage_source=excluded.usage_source,
                            rate_source=excluded.rate_source,
                            computed_at=excluded.computed_at
            """,
                        [
                            usage_date,
                            t.thread_id,
                            t.project_id,
                            estimated_cost,
                            selected_snapshot_id,
                            usage_source,
                            rate_source,
                            _now(),
                        ],
        )

    _rebuild_project_rollups(con)


class PipelineService:
    def run_refresh(self) -> str:
        ensure_db()
        run_id = f"run-{uuid.uuid4()}"
        started_at = _now()

        with get_connection() as con:
            con.execute(
                "INSERT INTO system_runs(run_id, started_at, completed_at, status, detail) VALUES (?, ?, NULL, 'running', '')",
                [run_id, started_at],
            )

        try:
            snapshot_id, captured_at, raw_hash, prices, source_status = fetch_pricing_snapshot()
            local = load_local_snapshot()

            with get_connection() as con:
                _upsert_pricing(con, snapshot_id, captured_at, raw_hash, prices, source_status)
                _upsert_threads(con, local["threads"])
                _upsert_thread_messages(con, local.get("messages") or [])
                _build_usage_and_cost(
                    con,
                    local["threads"],
                    local["log_daily"],
                    local.get("chat_turns_daily") or {},
                    local["prompt_chars_daily"],
                    snapshot_id,
                    local.get("token_usage_by_thread"),
                    local.get("token_usage_daily_by_thread"),
                    bool(local.get("has_logs_source", False)),
                )
                con.execute(
                    "UPDATE system_runs SET completed_at=?, status='success', detail=? WHERE run_id=?",
                    [_now(), json.dumps({"pricing_snapshot_id": snapshot_id}), run_id],
                )
        except Exception as exc:
            with get_connection() as con:
                con.execute(
                    "UPDATE system_runs SET completed_at=?, status='failed', detail=? WHERE run_id=?",
                    [_now(), str(exc), run_id],
                )
            raise

        return run_id

    def import_billing_csv(self, raw_bytes: bytes, source: str = "openai_billing_export") -> str:
        ensure_db()
        import_id = f"import-{uuid.uuid4()}"
        now = _now()
        text = raw_bytes.decode("utf-8")
        reader = csv.DictReader(io.StringIO(text))

        with get_connection() as con:
            for row in reader:
                con.execute(
                    """
                    INSERT INTO fact_billing_import(import_id, period_start, period_end, project_id, thread_id, amount_usd, source, imported_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        import_id,
                        row.get("period_start"),
                        row.get("period_end"),
                        row.get("project_id") or None,
                        row.get("thread_id") or None,
                        float(row.get("amount_usd") or 0),
                        row.get("source") or source,
                        now,
                    ],
                )

            # reconcile by project/day when thread-level is missing
            con.execute(
                """
                UPDATE fact_thread_cost_daily c
                SET reported_cost_usd = sub.amount_share,
                    cost_confidence = CASE WHEN sub.thread_level = 1 THEN 'reported' ELSE 'reconciled' END
                FROM (
                  SELECT
                    u.date,
                    u.thread_id,
                    COALESCE(
                      SUM(CASE WHEN b.thread_id = u.thread_id THEN b.amount_usd ELSE 0 END),
                      0
                    ) +
                    CASE
                      WHEN SUM(CASE WHEN b.thread_id IS NULL THEN b.amount_usd ELSE 0 END) > 0 THEN
                        SUM(CASE WHEN b.thread_id IS NULL THEN b.amount_usd ELSE 0 END)
                        / NULLIF(COUNT(*) OVER (PARTITION BY u.date, u.project_id), 0)
                      ELSE 0
                    END AS amount_share,
                    CASE WHEN SUM(CASE WHEN b.thread_id = u.thread_id THEN b.amount_usd ELSE 0 END) > 0 THEN 1 ELSE 0 END AS thread_level
                  FROM fact_thread_usage_daily u
                  LEFT JOIN fact_billing_import b
                    ON b.period_start <= u.date
                   AND b.period_end >= u.date
                   AND (b.project_id IS NULL OR b.project_id = u.project_id)
                  GROUP BY u.date, u.thread_id, u.project_id
                ) sub
                WHERE c.date = sub.date AND c.thread_id = sub.thread_id
                """
            )

        return import_id

    def run_cost_backfill(self) -> dict[str, int]:
        ensure_db()
        local = load_local_snapshot()
        threads_by_id = {thread.thread_id: thread for thread in local["threads"]}
        token_usage_by_thread: dict[str, dict[str, int]] = local.get("token_usage_by_thread") or {}
        token_usage_daily_by_thread: dict[tuple[str, str], dict[str, int]] = local.get("token_usage_daily_by_thread") or {}
        chat_turns_daily: dict[tuple[str, str], int] = local.get("chat_turns_daily") or {}
        log_daily: dict[tuple[str, str], dict[str, int]] = local.get("log_daily") or {}
        has_logs_source = bool(local.get("has_logs_source", False))

        updated_rows = 0
        with get_connection() as con:
            usage_rows = con.execute(
                """
                SELECT date, thread_id, project_id, tokens_total, input_tokens, output_tokens
                FROM fact_thread_usage_daily
                ORDER BY date, thread_id
                """
            ).fetchall()

            snapshot_price_cache: dict[str, dict[str, tuple[float, float, float]]] = {}
            latest_model_rate_cache: dict[str, tuple[float, float, float]] = {}
            for usage_date, thread_id, project_id, tokens_total, input_tokens, output_tokens in usage_rows:
                selected_snapshot_id = _select_pricing_snapshot_for_date(con, usage_date)
                if not selected_snapshot_id:
                    continue

                if selected_snapshot_id not in snapshot_price_cache:
                    snapshot_price_cache[selected_snapshot_id] = _load_prices(con, selected_snapshot_id)

                thread = threads_by_id.get(thread_id)
                model_key = (thread.model if thread and thread.model else "").lower()
                (input_rate, cached_rate, output_rate), rate_source = _resolve_model_rates(
                    con,
                    snapshot_price_cache[selected_snapshot_id],
                    model_key,
                    latest_model_rate_cache,
                )

                usage: dict[str, int] | None = None
                usage_source = "stored_usage"
                usage_date_key = usage_date.isoformat()
                if (usage_date_key, thread_id) in token_usage_daily_by_thread:
                    usage = token_usage_daily_by_thread[(usage_date_key, thread_id)]
                    usage_source = "rollout_daily"
                elif thread and thread.updated_at.date() == usage_date and thread_id in token_usage_by_thread:
                    usage = token_usage_by_thread[thread_id]
                    usage_source = "rollout_latest"
                elif input_tokens is not None and output_tokens is not None:
                    usage = {
                        "total_tokens": int(tokens_total or 0),
                        "input_tokens": int(input_tokens or 0),
                        "cached_input_tokens": 0,
                        "output_tokens": int(output_tokens or 0),
                        "reasoning_output_tokens": 0,
                    }

                estimated_cost, _, _ = _estimate_cost_for_tokens(
                    input_rate,
                    cached_rate,
                    output_rate,
                    float(tokens_total or 0),
                    usage,
                )

                if has_logs_source:
                    log = log_daily.get((usage_date_key, thread_id), {"message_events": 0, "error_events": 0, "warn_events": 0})
                else:
                    log = {"message_events": 0, "error_events": 0, "warn_events": 0}
                chat_turn_events = chat_turns_daily.get((usage_date_key, thread_id))

                if usage is not None:
                    usage_input_tokens = float(usage.get("input_tokens", 0))
                    usage_output_tokens = float(usage.get("output_tokens", 0))
                else:
                    usage_input_tokens = float(input_tokens or 0)
                    usage_output_tokens = float(output_tokens or 0)

                con.execute(
                    """
                    UPDATE fact_thread_usage_daily
                    SET input_tokens = ?,
                        output_tokens = ?,
                        message_events = ?,
                        chat_turn_events = COALESCE(?, chat_turn_events),
                        error_events = ?,
                        warn_events = ?
                    WHERE date = ? AND thread_id = ?
                    """,
                    [
                        usage_input_tokens,
                        usage_output_tokens,
                        int(log.get("message_events", 0)),
                        chat_turn_events,
                        int(log.get("error_events", 0)),
                        int(log.get("warn_events", 0)),
                        usage_date,
                        thread_id,
                    ],
                )

                con.execute(
                    """
                                        INSERT INTO fact_thread_cost_daily(date, thread_id, project_id, estimated_cost_usd, reported_cost_usd, cost_confidence, pricing_snapshot_id, usage_source, rate_source, computed_at)
                                        VALUES (?, ?, ?, ?, NULL, 'estimated', ?, ?, ?, ?)
                    ON CONFLICT(date, thread_id) DO UPDATE SET
                      estimated_cost_usd=excluded.estimated_cost_usd,
                      pricing_snapshot_id=excluded.pricing_snapshot_id,
                                            usage_source=excluded.usage_source,
                                            rate_source=excluded.rate_source,
                      computed_at=excluded.computed_at
                    """,
                                        [
                                                usage_date,
                                                thread_id,
                                                project_id,
                                                estimated_cost,
                                                selected_snapshot_id,
                                                usage_source,
                                                rate_source,
                                                _now(),
                                        ],
                )
                updated_rows += 1

            _rebuild_project_rollups(con)

        return {"rows_updated": updated_rows}


pipeline_service = PipelineService()
