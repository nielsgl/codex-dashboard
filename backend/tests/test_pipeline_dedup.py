from datetime import datetime, timezone

import duckdb

from codex_dashboard_backend.db import SCHEMA_SQL
from codex_dashboard_backend.ingest.local import ThreadMessageRow, ThreadRow
from codex_dashboard_backend.ingest.pricing import ModelPrice
from codex_dashboard_backend.services.pipeline import (
    _build_usage_and_cost,
    _select_pricing_snapshot_for_date,
    _upsert_pricing,
    _upsert_thread_messages,
    _upsert_threads,
)


def _thread_row(*, thread_id: str, model: str | None, title: str, updated_at: datetime) -> ThreadRow:
    return ThreadRow(
        thread_id=thread_id,
        project_id='Users_user_code_codex-dashboard',
        project_name='codex-dashboard',
        cwd_normalized='/Users/<user>/code/codex-dashboard',
        title_redacted=title,
        source='cli',
        model_provider='openai',
        model=model,
        reasoning_effort=None,
        created_at=datetime(2026, 4, 9, 12, 42, 52, tzinfo=timezone.utc),
        updated_at=updated_at,
        archived=False,
        cli_version='0.1.0',
        tokens_used=0,
    )


def test_upsert_threads_rollout_first_then_state_keeps_single_thread_row(tmp_path):
    db_path = tmp_path / 'analytics.duckdb'
    con = duckdb.connect(str(db_path))
    con.execute(SCHEMA_SQL)

    thread_id = '019d71d6-7211-79f1-8568-b8a513b2d853'

    # First refresh simulates fallback metadata from rollout (model unknown).
    _upsert_threads(
        con,
        [
            _thread_row(
                thread_id=thread_id,
                model=None,
                title='Fresh Thread',
                updated_at=datetime(2026, 4, 9, 12, 43, 0, tzinfo=timezone.utc),
            )
        ],
    )

    # Second refresh simulates canonical state thread materialization.
    _upsert_threads(
        con,
        [
            _thread_row(
                thread_id=thread_id,
                model='gpt-5.3-codex',
                title='Fresh Thread Canonical',
                updated_at=datetime(2026, 4, 9, 12, 43, 5, tzinfo=timezone.utc),
            )
        ],
    )

    total_rows = con.execute('SELECT COUNT(*) FROM dim_thread WHERE thread_id = ?', [thread_id]).fetchone()[0]
    row = con.execute(
        'SELECT thread_id, title_redacted, model, updated_at FROM dim_thread WHERE thread_id = ?',
        [thread_id],
    ).fetchone()

    con.close()

    assert total_rows == 1
    assert row[0] == thread_id
    assert row[1] == 'Fresh Thread Canonical'
    assert row[2] == 'gpt-5.3-codex'
    assert row[3] >= datetime(2026, 4, 9, 12, 43, 5)


def test_build_usage_and_cost_uses_cached_input_pricing_when_token_breakdown_present(tmp_path):
    db_path = tmp_path / 'analytics.duckdb'
    con = duckdb.connect(str(db_path))
    con.execute(SCHEMA_SQL)

    thread_id = '019d71d6-7211-79f1-8568-b8a513b2d853'
    snapshot_id = 'pricing-test'

    thread = _thread_row(
        thread_id=thread_id,
        model='gpt-5.3-codex',
        title='Thread with token breakdown',
        updated_at=datetime(2026, 4, 9, 12, 43, 5, tzinfo=timezone.utc),
    )
    thread.tokens_used = 20072
    _upsert_threads(con, [thread])

    con.execute(
        """
        INSERT INTO fact_model_pricing(pricing_snapshot_id, model, input_per_1m, cached_input_per_1m, output_per_1m, notes)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [snapshot_id, 'gpt-5.3-codex', 1.75, 0.175, 14.0, 'test'],
    )

    _build_usage_and_cost(
        con,
        [thread],
        {},
        {},
        {},
        snapshot_id,
        token_usage_by_thread={
            thread_id: {
                'total_tokens': 20072,
                'input_tokens': 20006,
                'cached_input_tokens': 3456,
                'output_tokens': 66,
                'reasoning_output_tokens': 49,
            }
        },
    )

    usage_row = con.execute(
        'SELECT input_tokens, output_tokens FROM fact_thread_usage_daily WHERE thread_id = ?',
        [thread_id],
    ).fetchone()
    estimated_cost = con.execute(
        'SELECT estimated_cost_usd FROM fact_thread_cost_daily WHERE thread_id = ?',
        [thread_id],
    ).fetchone()[0]
    con.close()

    assert usage_row == (20006.0, 66.0)
    assert abs(estimated_cost - 0.0304913) < 1e-9


def test_upsert_pricing_sets_effective_window_on_actual_rate_change(tmp_path):
    db_path = tmp_path / 'analytics.duckdb'
    con = duckdb.connect(str(db_path))
    con.execute(SCHEMA_SQL)

    _upsert_pricing(
        con,
        'pricing-live-1',
        datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc),
        'h1',
        [ModelPrice(model='gpt-5.3-codex', input_per_1m=1.75, cached_input_per_1m=0.175, output_per_1m=14.0)],
        'live',
    )
    _upsert_pricing(
        con,
        'pricing-live-2',
        datetime(2026, 4, 2, 9, 0, 0, tzinfo=timezone.utc),
        'h2',
        [ModelPrice(model='gpt-5.3-codex', input_per_1m=1.75, cached_input_per_1m=0.175, output_per_1m=14.0)],
        'live',
    )
    _upsert_pricing(
        con,
        'pricing-live-3',
        datetime(2026, 4, 3, 9, 0, 0, tzinfo=timezone.utc),
        'h3',
        [ModelPrice(model='gpt-5.3-codex', input_per_1m=1.90, cached_input_per_1m=0.190, output_per_1m=15.0)],
        'live',
    )

    rows = con.execute(
        """
        SELECT pricing_snapshot_id, effective_from, effective_to
        FROM dim_pricing_snapshot
        ORDER BY captured_at
        """
    ).fetchall()
    con.close()

    assert str(rows[0][1]) == '2026-04-01'
    assert str(rows[0][2]) == '2026-04-03'
    assert str(rows[1][1]) == '2026-04-02'
    assert str(rows[1][2]) == '2026-04-03'
    assert str(rows[2][1]) == '2026-04-03'
    assert rows[2][2] is None


def test_upsert_thread_messages_is_idempotent_by_message_id(tmp_path):
    db_path = tmp_path / 'analytics.duckdb'
    con = duckdb.connect(str(db_path))
    con.execute(SCHEMA_SQL)

    row = ThreadMessageRow(
        message_id='msg-1',
        thread_id='thread-1',
        project_id='proj-1',
        project_name='symphony',
        session_directory='/Users/<user>/code/symphony',
        message_timestamp=datetime(2026, 4, 10, 12, 0, tzinfo=timezone.utc),
        role='assistant',
        text_unredacted='Implementing workflow search',
        text_normalized='implementing workflow search',
        text_stemmed='implement workflow search',
    )

    _upsert_thread_messages(con, [row])
    _upsert_thread_messages(con, [row])

    count = con.execute('SELECT COUNT(*) FROM fact_thread_messages WHERE message_id = ?', ['msg-1']).fetchone()[0]
    con.close()

    assert count == 1


def test_select_pricing_snapshot_for_date_prefers_live_over_fallback(tmp_path):
    db_path = tmp_path / 'analytics.duckdb'
    con = duckdb.connect(str(db_path))
    con.execute(SCHEMA_SQL)

    _upsert_pricing(
        con,
        'pricing-fallback-1',
        datetime(2026, 4, 1, 8, 0, 0, tzinfo=timezone.utc),
        'fallback',
        [ModelPrice(model='gpt-5.3-codex', input_per_1m=1.75, cached_input_per_1m=0.175, output_per_1m=14.0)],
        'fallback',
    )
    _upsert_pricing(
        con,
        'pricing-live-1',
        datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc),
        'h1',
        [ModelPrice(model='gpt-5.3-codex', input_per_1m=1.75, cached_input_per_1m=0.175, output_per_1m=14.0)],
        'live',
    )

    selected = _select_pricing_snapshot_for_date(con, datetime(2026, 4, 1, tzinfo=timezone.utc).date())
    con.close()

    assert selected == 'pricing-live-1'
