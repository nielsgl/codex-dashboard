from __future__ import annotations

import duckdb
from contextlib import contextmanager
from pathlib import Path

from .config import settings


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dim_project (
  project_id TEXT PRIMARY KEY,
  project_name TEXT NOT NULL,
  cwd_normalized TEXT NOT NULL,
  owner_label TEXT,
  first_seen_at TIMESTAMP,
  last_seen_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_thread (
  thread_id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  title_redacted TEXT,
  source TEXT,
  model_provider TEXT,
  model TEXT,
  reasoning_effort TEXT,
  created_at TIMESTAMP,
  updated_at TIMESTAMP,
  archived BOOLEAN,
  cli_version TEXT
);

CREATE TABLE IF NOT EXISTS fact_thread_usage_daily (
  date DATE,
  thread_id TEXT,
  project_id TEXT,
  tokens_total DOUBLE,
  input_tokens DOUBLE,
  output_tokens DOUBLE,
  prompt_chars_est DOUBLE,
  message_events BIGINT,
  chat_turn_events BIGINT,
  error_events BIGINT,
  warn_events BIGINT,
  PRIMARY KEY (date, thread_id)
);

CREATE TABLE IF NOT EXISTS fact_thread_cost_daily (
  date DATE,
  thread_id TEXT,
  project_id TEXT,
  estimated_cost_usd DOUBLE,
  reported_cost_usd DOUBLE,
  cost_confidence TEXT,
  pricing_snapshot_id TEXT,
  usage_source TEXT,
  rate_source TEXT,
  computed_at TIMESTAMP,
  PRIMARY KEY (date, thread_id)
);

CREATE TABLE IF NOT EXISTS fact_thread_messages (
  message_id TEXT PRIMARY KEY,
  thread_id TEXT NOT NULL,
  project_id TEXT NOT NULL,
  project_name TEXT NOT NULL,
  session_directory TEXT,
  message_timestamp TIMESTAMP NOT NULL,
  role TEXT NOT NULL,
  text_unredacted TEXT NOT NULL,
  text_normalized TEXT NOT NULL,
  text_stemmed TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_project_rollup_daily (
  date DATE,
  project_id TEXT,
  threads_created BIGINT,
  threads_active BIGINT,
  tokens_total DOUBLE,
  log_events_total BIGINT,
  chat_turn_events_total BIGINT,
  estimated_cost_usd DOUBLE,
  reported_cost_usd DOUBLE,
  error_rate DOUBLE,
  PRIMARY KEY (date, project_id)
);

CREATE TABLE IF NOT EXISTS dim_pricing_snapshot (
  pricing_snapshot_id TEXT PRIMARY KEY,
  source_url TEXT,
  captured_at TIMESTAMP,
  effective_from DATE,
  effective_to DATE,
  raw_snapshot_hash TEXT,
  source_status TEXT
);

CREATE TABLE IF NOT EXISTS fact_model_pricing (
  pricing_snapshot_id TEXT,
  model TEXT,
  input_per_1m DOUBLE,
  cached_input_per_1m DOUBLE,
  output_per_1m DOUBLE,
  notes TEXT,
  PRIMARY KEY (pricing_snapshot_id, model)
);

CREATE TABLE IF NOT EXISTS fact_billing_import (
  import_id TEXT,
  period_start DATE,
  period_end DATE,
  project_id TEXT,
  thread_id TEXT,
  amount_usd DOUBLE,
  source TEXT,
  imported_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS system_runs (
  run_id TEXT PRIMARY KEY,
  started_at TIMESTAMP,
  completed_at TIMESTAMP,
  status TEXT,
  detail TEXT
);
"""


def ensure_db() -> None:
    settings.app_data_dir.mkdir(parents=True, exist_ok=True)
    with get_connection() as con:
        con.execute(SCHEMA_SQL)
        _ensure_compatible_schema(con)


def _has_column(con: duckdb.DuckDBPyConnection, table: str, column: str) -> bool:
    row = con.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.columns
        WHERE table_schema = 'main' AND table_name = ? AND column_name = ?
        """,
        [table, column],
    ).fetchone()
    return bool(row and row[0] > 0)


def _ensure_compatible_schema(con: duckdb.DuckDBPyConnection) -> None:
    if not _has_column(con, "dim_pricing_snapshot", "source_status"):
        con.execute("ALTER TABLE dim_pricing_snapshot ADD COLUMN source_status TEXT")

    if not _has_column(con, "fact_thread_cost_daily", "computed_at"):
        con.execute("ALTER TABLE fact_thread_cost_daily ADD COLUMN computed_at TIMESTAMP")

    if not _has_column(con, "fact_thread_cost_daily", "usage_source"):
      con.execute("ALTER TABLE fact_thread_cost_daily ADD COLUMN usage_source TEXT")

    if not _has_column(con, "fact_thread_cost_daily", "rate_source"):
      con.execute("ALTER TABLE fact_thread_cost_daily ADD COLUMN rate_source TEXT")

    if not _has_column(con, "fact_thread_usage_daily", "chat_turn_events"):
      con.execute("ALTER TABLE fact_thread_usage_daily ADD COLUMN chat_turn_events BIGINT")

    if not _has_column(con, "fact_project_rollup_daily", "log_events_total"):
      con.execute("ALTER TABLE fact_project_rollup_daily ADD COLUMN log_events_total BIGINT")

    if not _has_column(con, "fact_project_rollup_daily", "chat_turn_events_total"):
      con.execute("ALTER TABLE fact_project_rollup_daily ADD COLUMN chat_turn_events_total BIGINT")

    if not _has_column(con, "fact_thread_messages", "text_normalized"):
      con.execute("ALTER TABLE fact_thread_messages ADD COLUMN text_normalized TEXT")

    if not _has_column(con, "fact_thread_messages", "text_stemmed"):
      con.execute("ALTER TABLE fact_thread_messages ADD COLUMN text_stemmed TEXT")


@contextmanager
def get_connection(path: Path | None = None):
    con = duckdb.connect(str(path or settings.duckdb_path))
    try:
        yield con
    finally:
        con.close()
