import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from codex_dashboard_backend.ingest.local import (
    _read_logs_daily,
    _read_session_rollout_threads,
    read_rollout_chat_turns_daily,
    read_rollout_token_usage_daily,
    read_rollout_token_usage_map,
    read_thread_chat_turn_breakdown,
    read_thread_token_usage_from_rollout,
    read_thread_transcript_redacted,
)


def test_read_logs_daily_returns_empty_when_logs_table_missing(tmp_path: Path):
    db_path = tmp_path / "logs_1.sqlite"
    con = sqlite3.connect(str(db_path))
    con.execute("CREATE TABLE something_else(id INTEGER PRIMARY KEY)")
    con.commit()
    con.close()

    assert _read_logs_daily(db_path) == {}


def test_read_logs_daily_aggregates_by_day_and_thread(tmp_path: Path):
    db_path = tmp_path / "logs_1.sqlite"
    con = sqlite3.connect(str(db_path))
    con.execute("CREATE TABLE logs(ts INTEGER, thread_id TEXT, level TEXT)")
    con.execute(
        "INSERT INTO logs(ts, thread_id, level) VALUES (1704067200, 't1', 'INFO')"
    )
    con.execute(
        "INSERT INTO logs(ts, thread_id, level) VALUES (1704067200, 't1', 'WARN')"
    )
    con.execute(
        "INSERT INTO logs(ts, thread_id, level) VALUES (1704067200, 't1', 'ERROR')"
    )
    con.execute(
        "INSERT INTO logs(ts, thread_id, level) VALUES (1704067200, 't2', 'INFO')"
    )
    con.commit()
    con.close()

    result = _read_logs_daily(db_path)

    assert result[("2024-01-01", "t1")] == {
        "message_events": 3,
        "error_events": 1,
        "warn_events": 1,
    }
    assert result[("2024-01-01", "t2")] == {
        "message_events": 1,
        "error_events": 0,
        "warn_events": 0,
    }


def test_read_session_rollout_threads_includes_orphan_thread(tmp_path: Path):
    now = datetime.now(timezone.utc)
    rollout_dir = (
        tmp_path
        / "sessions"
        / f"{now.year:04d}"
        / f"{now.month:02d}"
        / f"{now.day:02d}"
    )
    rollout_dir.mkdir(parents=True)
    rollout_file = rollout_dir / "rollout-test.jsonl"
    rollout_file.write_text(
        '{"timestamp":"2026-04-09T10:42:52.563Z","type":"session_meta","payload":{"id":"thread-orphan","cwd":"/Users/alice/code/my-app","source":"cli","model_provider":"openai","cli_version":"0.1.0","thread_name":"Fresh Thread"}}\n',
        encoding="utf-8",
    )

    result = _read_session_rollout_threads(
        tmp_path, known_thread_ids=set(), max_age_days=30
    )

    assert len(result) == 1
    row = result[0]
    assert row.thread_id == "thread-orphan"
    assert row.project_id == "Users_user_code_my-app"
    assert row.project_name == "my-app"
    assert row.cwd_normalized == "/Users/<user>/code/my-app"
    assert row.title_redacted == "Fresh Thread"
    assert row.tokens_used == 0


def test_read_session_rollout_threads_skips_known_and_malformed_lines(tmp_path: Path):
    now = datetime.now(timezone.utc)
    rollout_dir = (
        tmp_path
        / "sessions"
        / f"{now.year:04d}"
        / f"{now.month:02d}"
        / f"{now.day:02d}"
    )
    rollout_dir.mkdir(parents=True)
    rollout_file = rollout_dir / "rollout-test.jsonl"
    rollout_file.write_text(
        "\n".join(
            [
                "{not-json}",
                '{"type":"event_msg","payload":{}}',
                '{"timestamp":"2026-04-09T10:42:52.563Z","type":"session_meta","payload":{"id":"thread-known","cwd":"/Users/alice/code/my-app"}}',
                '{"timestamp":"2026-04-09T10:42:52.563Z","type":"session_meta","payload":{"id":"thread-fresh","cwd":"/Users/alice/code/another-app"}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = _read_session_rollout_threads(
        tmp_path, known_thread_ids={"thread-known"}, max_age_days=30
    )

    assert [row.thread_id for row in result] == ["thread-fresh"]


def test_read_thread_token_usage_from_rollout_reads_latest_token_count(tmp_path: Path):
    now = datetime.now(timezone.utc)
    thread_id = "019d71d6-7211-79f1-8568-b8a513b2d853"
    rollout_dir = (
        tmp_path
        / "sessions"
        / f"{now.year:04d}"
        / f"{now.month:02d}"
        / f"{now.day:02d}"
    )
    rollout_dir.mkdir(parents=True)
    rollout_file = rollout_dir / f"rollout-{thread_id}.jsonl"
    rollout_file.write_text(
        "\n".join(
            [
                '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":100,"cached_input_tokens":10,"output_tokens":5,"reasoning_output_tokens":2,"total_tokens":105}}}}',
                '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":120,"cached_input_tokens":12,"output_tokens":6,"reasoning_output_tokens":3,"total_tokens":126}}}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = read_thread_token_usage_from_rollout(tmp_path, thread_id)

    assert result == {
        "total_tokens": 126,
        "input_tokens": 120,
        "cached_input_tokens": 12,
        "output_tokens": 6,
        "reasoning_output_tokens": 3,
    }


def test_read_rollout_token_usage_map_uses_session_meta_thread_id(tmp_path: Path):
    now = datetime.now(timezone.utc)
    thread_id = "019d71d6-7211-79f1-8568-b8a513b2d853"
    rollout_dir = (
        tmp_path
        / "sessions"
        / f"{now.year:04d}"
        / f"{now.month:02d}"
        / f"{now.day:02d}"
    )
    rollout_dir.mkdir(parents=True)
    rollout_file = rollout_dir / "rollout-without-id-in-name.jsonl"
    rollout_file.write_text(
        "\n".join(
            [
                f'{{"type":"session_meta","payload":{{"id":"{thread_id}"}}}}',
                '{"type":"event_msg","payload":{"type":"token_count","info":{"last_token_usage":{"input_tokens":16550,"cached_input_tokens":3456,"output_tokens":66,"reasoning_output_tokens":49,"total_tokens":16616}}}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = read_rollout_token_usage_map(tmp_path, [thread_id])

    assert result[thread_id] == {
        "total_tokens": 16616,
        "input_tokens": 16550,
        "cached_input_tokens": 3456,
        "output_tokens": 66,
        "reasoning_output_tokens": 49,
    }


def test_read_thread_token_usage_from_rollout_returns_none_when_missing(tmp_path: Path):
    assert read_thread_token_usage_from_rollout(tmp_path, "missing-thread") is None


def test_read_rollout_chat_turns_daily_counts_user_and_assistant_messages(
    tmp_path: Path,
):
    now = datetime.now(timezone.utc)
    thread_id = "019d71d6-7211-79f1-8568-b8a513b2d853"
    rollout_dir = (
        tmp_path
        / "sessions"
        / f"{now.year:04d}"
        / f"{now.month:02d}"
        / f"{now.day:02d}"
    )
    rollout_dir.mkdir(parents=True)
    rollout_file = rollout_dir / f"rollout-{thread_id}.jsonl"
    rollout_file.write_text(
        "\n".join(
            [
                f'{{"type":"session_meta","payload":{{"id":"{thread_id}"}}}}',
                f'{{"timestamp":"{now.strftime("%Y-%m-%dT12:00:00Z")}","type":"response_item","payload":{{"type":"message","role":"user"}}}}',
                f'{{"timestamp":"{now.strftime("%Y-%m-%dT12:01:00Z")}","type":"response_item","payload":{{"type":"message","role":"assistant"}}}}',
                f'{{"timestamp":"{now.strftime("%Y-%m-%dT12:02:00Z")}","type":"response_item","payload":{{"type":"reasoning"}}}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = read_rollout_chat_turns_daily(tmp_path, [thread_id], max_age_days=30)

    date_key = now.date().isoformat()
    assert result[(date_key, thread_id)] == 2


def test_read_thread_chat_turn_breakdown_includes_roles_total_and_unique_turn_ids(
    tmp_path: Path,
):
    now = datetime.now(timezone.utc)
    thread_id = "019d723d-c1f2-780f-97fe-f31dbd72ea10"
    rollout_dir = (
        tmp_path
        / "sessions"
        / f"{now.year:04d}"
        / f"{now.month:02d}"
        / f"{now.day:02d}"
    )
    rollout_dir.mkdir(parents=True)
    rollout_file = rollout_dir / f"rollout-{thread_id}.jsonl"
    rollout_file.write_text(
        "\n".join(
            [
                f'{{"type":"session_meta","payload":{{"id":"{thread_id}"}}}}',
                f'{{"timestamp":"{now.strftime("%Y-%m-%dT12:00:00Z")}","type":"response_item","turn_context":{{"turn_id":"turn-1"}},"payload":{{"type":"message","role":"user"}}}}',
                f'{{"timestamp":"{now.strftime("%Y-%m-%dT12:01:00Z")}","type":"response_item","turn_context":{{"turn_id":"turn-1"}},"payload":{{"type":"message","role":"assistant"}}}}',
                f'{{"timestamp":"{now.strftime("%Y-%m-%dT12:02:00Z")}","type":"response_item","turn_context":{{"turn_id":"turn-2"}},"payload":{{"type":"message","role":"assistant"}}}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = read_thread_chat_turn_breakdown(tmp_path, thread_id)

    assert result is not None
    assert result["user_messages"] == 1
    assert result["assistant_messages"] == 2
    assert result["total_messages"] == 3
    assert result["turn_context_count"] == 2
    assert result["unique_turn_id_count"] == 2
    assert result["daily"][0]["total_messages"] == 3


def test_read_rollout_token_usage_daily_computes_daily_deltas(tmp_path: Path):
    now = datetime.now(timezone.utc)
    thread_id = "019d71d6-7211-79f1-8568-b8a513b2d853"
    day1 = now.replace(hour=10, minute=0, second=0, microsecond=0)
    day2 = day1 + timedelta(days=1)

    rollout_dir_1 = (
        tmp_path
        / "sessions"
        / f"{day1.year:04d}"
        / f"{day1.month:02d}"
        / f"{day1.day:02d}"
    )
    rollout_dir_2 = (
        tmp_path
        / "sessions"
        / f"{day2.year:04d}"
        / f"{day2.month:02d}"
        / f"{day2.day:02d}"
    )
    rollout_dir_1.mkdir(parents=True)
    rollout_dir_2.mkdir(parents=True)

    (rollout_dir_1 / f"rollout-{thread_id}.jsonl").write_text(
        "\n".join(
            [
                f'{{"type":"session_meta","payload":{{"id":"{thread_id}"}}}}',
                f'{{"timestamp":"{day1.strftime("%Y-%m-%dT10:00:00Z")}","type":"event_msg","payload":{{"type":"token_count","info":{{"total_token_usage":{{"input_tokens":100,"cached_input_tokens":10,"output_tokens":20,"reasoning_output_tokens":5,"total_tokens":120}}}}}}}}',
                f'{{"timestamp":"{day1.strftime("%Y-%m-%dT11:00:00Z")}","type":"event_msg","payload":{{"type":"token_count","info":{{"total_token_usage":{{"input_tokens":180,"cached_input_tokens":20,"output_tokens":40,"reasoning_output_tokens":9,"total_tokens":220}}}}}}}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    (rollout_dir_2 / f"rollout-{thread_id}.jsonl").write_text(
        "\n".join(
            [
                f'{{"type":"session_meta","payload":{{"id":"{thread_id}"}}}}',
                f'{{"timestamp":"{day2.strftime("%Y-%m-%dT10:00:00Z")}","type":"event_msg","payload":{{"type":"token_count","info":{{"total_token_usage":{{"input_tokens":240,"cached_input_tokens":40,"output_tokens":80,"reasoning_output_tokens":12,"total_tokens":320}}}}}}}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = read_rollout_token_usage_daily(tmp_path, [thread_id])

    day1_key = day1.date().isoformat()
    day2_key = day2.date().isoformat()
    assert result[(day1_key, thread_id)] == {
        "total_tokens": 220,
        "input_tokens": 180,
        "cached_input_tokens": 20,
        "output_tokens": 40,
        "reasoning_output_tokens": 9,
    }
    assert result[(day2_key, thread_id)] == {
        "total_tokens": 100,
        "input_tokens": 60,
        "cached_input_tokens": 20,
        "output_tokens": 40,
        "reasoning_output_tokens": 3,
    }


def test_read_thread_transcript_redacted_returns_role_timestamp_and_text(
    tmp_path: Path,
):
    now = datetime.now(timezone.utc)
    thread_id = "019d723d-c1f2-780f-97fe-f31dbd72ea10"
    rollout_dir = (
        tmp_path
        / "sessions"
        / f"{now.year:04d}"
        / f"{now.month:02d}"
        / f"{now.day:02d}"
    )
    rollout_dir.mkdir(parents=True)
    rollout_file = rollout_dir / f"rollout-{thread_id}.jsonl"
    rollout_file.write_text(
        "\n".join(
            [
                f'{{"type":"session_meta","payload":{{"id":"{thread_id}"}}}}',
                f'{{"timestamp":"{now.strftime("%Y-%m-%dT12:00:00Z")}","type":"response_item","payload":{{"type":"message","role":"user","content":[{{"text":"Email me at test@example.com from /Users/alice/code/project"}}]}}}}',
                f'{{"timestamp":"{now.strftime("%Y-%m-%dT12:01:00Z")}","type":"response_item","payload":{{"type":"message","role":"assistant","content":[{{"text":"Use token sk-abc123456789 and Bearer abc.def"}}]}}}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = read_thread_transcript_redacted(tmp_path, thread_id)

    assert result is not None
    assert result["total_messages"] == 2
    assert len(result["items"]) == 2
    assert result["items"][0]["role"] == "user"
    assert result["items"][1]["role"] == "assistant"
    assert "[REDACTED_EMAIL]" in result["items"][0]["text_redacted"]
    assert "[REDACTED_PATH]" in result["items"][0]["text_redacted"]
    assert "[REDACTED_TOKEN]" in result["items"][1]["text_redacted"]


def test_read_thread_transcript_redacted_returns_none_when_no_messages(tmp_path: Path):
    now = datetime.now(timezone.utc)
    thread_id = "019d71d6-7211-79f1-8568-b8a513b2d853"
    rollout_dir = (
        tmp_path
        / "sessions"
        / f"{now.year:04d}"
        / f"{now.month:02d}"
        / f"{now.day:02d}"
    )
    rollout_dir.mkdir(parents=True)
    rollout_file = rollout_dir / f"rollout-{thread_id}.jsonl"
    rollout_file.write_text(
        f'{{"type":"session_meta","payload":{{"id":"{thread_id}"}}}}\n',
        encoding="utf-8",
    )

    assert read_thread_transcript_redacted(tmp_path, thread_id) is None


def test_read_thread_transcript_redacted_masks_sensitive_instruction_payloads(
    tmp_path: Path,
):
    now = datetime.now(timezone.utc)
    thread_id = "019d723d-c1f2-780f-97fe-f31dbd72ea11"
    rollout_dir = (
        tmp_path
        / "sessions"
        / f"{now.year:04d}"
        / f"{now.month:02d}"
        / f"{now.day:02d}"
    )
    rollout_dir.mkdir(parents=True)
    rollout_file = rollout_dir / f"rollout-{thread_id}.jsonl"
    rollout_file.write_text(
        "\n".join(
            [
                f'{{"type":"session_meta","payload":{{"id":"{thread_id}"}}}}',
                f'{{"timestamp":"{now.strftime("%Y-%m-%dT12:00:00Z")}","type":"response_item","payload":{{"type":"message","role":"user","content":[{{"text":"# AGENTS.md <INSTRUCTIONS> very private data"}}]}}}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = read_thread_transcript_redacted(tmp_path, thread_id)

    assert result is not None
    assert result["items"][0]["text_redacted"] == "[REDACTED_SENSITIVE_CONTENT]"


def test_read_thread_transcript_redacted_can_include_unredacted_text(tmp_path: Path):
    now = datetime.now(timezone.utc)
    thread_id = "019d723d-c1f2-780f-97fe-f31dbd72ea12"
    rollout_dir = (
        tmp_path
        / "sessions"
        / f"{now.year:04d}"
        / f"{now.month:02d}"
        / f"{now.day:02d}"
    )
    rollout_dir.mkdir(parents=True)
    rollout_file = rollout_dir / f"rollout-{thread_id}.jsonl"
    rollout_file.write_text(
        "\n".join(
            [
                f'{{"type":"session_meta","payload":{{"id":"{thread_id}"}}}}',
                f'{{"timestamp":"{now.strftime("%Y-%m-%dT12:00:00Z")}","type":"response_item","payload":{{"type":"message","role":"user","content":[{{"text":"hello from /Users/alice/code/project"}}]}}}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = read_thread_transcript_redacted(
        tmp_path,
        thread_id,
        include_unredacted=True,
    )

    assert result is not None
    assert "text_unredacted" in result["items"][0]
    assert "/Users/alice/code/project" in result["items"][0]["text_unredacted"]
    assert "[REDACTED_PATH]" in result["items"][0]["text_redacted"]
