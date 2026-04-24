from __future__ import annotations

import io
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient

from codex_dashboard_backend.api import routes as routes_module
from codex_dashboard_backend.config import settings
from codex_dashboard_backend.db import ensure_db, get_connection
from codex_dashboard_backend.main import app


def _seed_data() -> None:
    with get_connection() as con:
        con.execute(
            """
            INSERT INTO dim_project(project_id, project_name, cwd_normalized, owner_label, first_seen_at, last_seen_at)
            VALUES
              ('proj-root', 'symphony', '/Users/<user>/code/symphony', NULL, '2026-04-10 10:00:00', '2026-04-14 10:00:00'),
              ('proj-wt', 'symphony', '/Users/<user>/.codex/worktrees/feature-123/symphony', NULL, '2026-04-10 10:00:00', '2026-04-14 10:00:00'),
              ('proj-other', 'atlas', '/Users/<user>/code/atlas', NULL, '2026-04-10 10:00:00', '2026-04-14 10:00:00')
            """
        )
        con.execute(
            """
            INSERT INTO dim_thread(thread_id, project_id, title_redacted, source, model_provider, model, reasoning_effort, created_at, updated_at, archived, cli_version)
            VALUES
              ('t-root', 'proj-root', 'Root thread', 'cli', 'openai', 'gpt-5.3-codex', NULL, '2026-04-10 10:00:00', '2026-04-11 11:00:00', FALSE, '0.1.0'),
              ('t-wt', 'proj-wt', 'Worktree thread', 'cli', 'openai', 'gpt-5.3-codex', NULL, '2026-04-11 09:00:00', '2026-04-12 12:00:00', FALSE, '0.1.0'),
              ('t-other', 'proj-other', 'Other thread', 'cli', 'openai', 'gpt-5.3-codex', NULL, '2026-04-11 09:00:00', '2026-04-13 12:00:00', FALSE, '0.1.0'),
              ('t-silent', 'proj-root', 'Silent thread', 'cli', 'openai', 'gpt-5.3-codex', NULL, '2026-04-11 09:00:00', '2026-04-14 12:00:00', FALSE, '0.1.0')
            """
        )
        con.execute(
            """
            INSERT INTO fact_thread_usage_daily(date, thread_id, project_id, tokens_total, input_tokens, output_tokens, prompt_chars_est, message_events, chat_turn_events, error_events, warn_events)
            VALUES
              ('2026-04-11', 't-root', 'proj-root', 1000, 650, 350, 0, 10, 4, 1, 0),
              ('2026-04-12', 't-wt', 'proj-wt', 500, 300, 200, 0, 6, 3, 0, 1),
              ('2026-04-13', 't-other', 'proj-other', 700, 420, 280, 0, 8, 2, 0, 0),
              ('2026-04-14', 't-silent', 'proj-root', 0, 0, 0, 0, 0, 0, 0, 0)
            """
        )
        con.execute(
            """
            INSERT INTO fact_thread_cost_daily(date, thread_id, project_id, estimated_cost_usd, reported_cost_usd, cost_confidence, pricing_snapshot_id, usage_source, rate_source, computed_at)
            VALUES
              ('2026-04-11', 't-root', 'proj-root', 1.00, NULL, 'estimated', 'snap-live', 'rollout_latest', 'snapshot_model', '2026-04-11 11:00:00'),
              ('2026-04-12', 't-wt', 'proj-wt', 0.60, NULL, 'estimated', 'snap-live', 'rollout_latest', 'snapshot_model', '2026-04-12 12:00:00'),
              ('2026-04-13', 't-other', 'proj-other', 0.80, 0.75, 'reported', 'snap-live', 'stored_usage', 'snapshot_model', '2026-04-13 12:00:00'),
              ('2026-04-14', 't-silent', 'proj-root', 0.00, NULL, 'estimated', 'snap-live', 'stored_usage', 'snapshot_model', '2026-04-14 12:00:00')
            """
        )
        con.execute(
            """
            INSERT INTO fact_project_rollup_daily(date, project_id, threads_created, threads_active, tokens_total, log_events_total, chat_turn_events_total, estimated_cost_usd, reported_cost_usd, error_rate)
            VALUES
              ('2026-04-11', 'proj-root', 1, 1, 1000, 10, 4, 1.00, 0.00, 0.10),
              ('2026-04-12', 'proj-wt', 1, 1, 500, 6, 3, 0.60, 0.00, 0.00),
              ('2026-04-13', 'proj-other', 1, 1, 700, 8, 2, 0.80, 0.75, 0.00),
              ('2026-04-14', 'proj-root', 0, 1, 0, 0, 0, 0.00, 0.00, 0.00)
            """
        )
        con.execute(
            """
            INSERT INTO dim_pricing_snapshot(pricing_snapshot_id, source_url, captured_at, effective_from, effective_to, raw_snapshot_hash, source_status)
            VALUES
              ('snap-live', 'https://openai.com/api/pricing/', '2026-04-10 09:00:00', '2026-04-10', NULL, 'h1', 'live')
            """
        )
        con.execute(
            """
            INSERT INTO fact_model_pricing(pricing_snapshot_id, model, input_per_1m, cached_input_per_1m, output_per_1m, notes)
            VALUES
              ('snap-live', 'gpt-5.3-codex', 1.75, 0.175, 14.00, '')
            """
        )
        con.execute(
            """
            INSERT INTO system_runs(run_id, started_at, completed_at, status, detail)
            VALUES ('run-seeded', '2026-04-14 09:00:00', '2026-04-14 09:01:00', 'success', '')
            """
        )
        con.execute(
            """
            INSERT INTO fact_thread_messages(
              message_id, thread_id, project_id, project_name, session_directory, message_timestamp, role,
              text_unredacted, text_normalized, text_stemmed
            )
            VALUES
              ('m-root-1', 't-root', 'proj-root', 'symphony', '/Users/<user>/code/symphony', '2026-04-11 10:55:00', 'assistant',
               'We are implementing workflows for this project.', 'we are implementing workflows for this project', 'we are implement workflow for thi project'),
              ('m-root-2', 't-root', 'proj-root', 'symphony', '/Users/<user>/code/symphony', '2026-04-11 10:56:00', 'user',
               'Please implement workflow diagnostics', 'please implement workflow diagnostics', 'please implement workflow diagnostic'),
              ('m-root-3', 't-root', 'proj-root', 'symphony', '/Users/<user>/code/symphony', '2026-04-11 10:57:00', 'assistant',
               'Add elicitation handling for workflow policies.', 'add elicitation handling for workflow policies', 'add elicitation handl for workflow policy'),
              ('m-wt-1', 't-wt', 'proj-wt', 'symphony', '/Users/<user>/.codex/worktrees/feature-123/symphony', '2026-04-12 11:56:00', 'assistant',
               'Can we improve this worker flow?', 'can we improve this worker flow', 'can we improve thi worker flow'),
              ('m-other-1', 't-other', 'proj-other', 'atlas', '/Users/<user>/code/atlas', '2026-04-13 11:56:00', 'assistant',
               'Atlas deployment completed successfully.', 'atlas deployment completed successfully', 'atla deployment complet successful'),
              ('m-silent-1', 't-silent', 'proj-root', 'symphony', '/Users/<user>/code/symphony', '2026-04-14 11:56:00', 'assistant',
               'Silent thread workflow trace.', 'silent thread workflow trace', 'silent thread workflow trace')
            """
        )


def _mock_transcript(thread_id: str) -> dict:
    if thread_id == "t-wt":
        return {
            "total_messages": 2,
            "items": [
                {"timestamp": "2026-04-12T11:55:00Z", "role": "assistant", "text_redacted": "Can you confirm the expected behavior?"},
                {"timestamp": "2026-04-12T11:56:00Z", "role": "assistant", "text_redacted": "Should we proceed with this change?"},
            ],
        }
    if thread_id == "t-root":
        return {
            "total_messages": 2,
            "items": [
                {"timestamp": "2026-04-11T10:55:00Z", "role": "assistant", "text_redacted": "Running apply_patch and then uv run pytest."},
                {"timestamp": "2026-04-11T10:56:00Z", "role": "assistant", "text_redacted": "Applied patch successfully."},
            ],
        }
    return {
        "total_messages": 1,
        "items": [
            {"timestamp": "2026-04-13T11:56:00Z", "role": "assistant", "text_redacted": "Completed."},
        ],
    }


def _configure_env(tmp_path: Path, monkeypatch, seed: bool):
    app_data_dir = tmp_path / "app-data"
    codex_home = tmp_path / "codex-home"
    app_data_dir.mkdir(parents=True, exist_ok=True)
    codex_home.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(settings, "duckdb_path", app_data_dir / "analytics.duckdb", raising=False)
    monkeypatch.setattr(settings, "app_data_dir", app_data_dir, raising=False)
    monkeypatch.setattr(settings, "codex_home", codex_home, raising=False)
    monkeypatch.setattr(settings, "scheduler_enabled", False, raising=False)
    monkeypatch.setattr(settings, "live_refresh_enabled", False, raising=False)
    monkeypatch.setattr(settings, "unredacted_viewing_enabled", False, raising=False)

    monkeypatch.setattr(routes_module.pipeline_service, "run_refresh", lambda: "run-refresh-1")
    monkeypatch.setattr(routes_module.pipeline_service, "run_cost_backfill", lambda: {"rows_updated": 7})
    monkeypatch.setattr(routes_module.pipeline_service, "import_billing_csv", lambda data, source: "import-1")

    monkeypatch.setattr(
        routes_module,
        "read_thread_token_usage_from_rollout",
        lambda codex_home, thread_id: {
            "total_tokens": 100,
            "input_tokens": 70,
            "cached_input_tokens": 10,
            "output_tokens": 30,
            "reasoning_output_tokens": 5,
        },
    )
    monkeypatch.setattr(
        routes_module,
        "read_thread_chat_turn_breakdown",
        lambda codex_home, thread_id: {
            "user_messages": 2,
            "assistant_messages": 2,
            "total_messages": 4,
            "turn_context_count": 2,
            "unique_turn_id_count": 2,
            "daily": [],
        },
    )
    monkeypatch.setattr(
        routes_module,
        "read_thread_transcript_redacted",
        lambda codex_home, thread_id, include_unredacted=False: _mock_transcript(thread_id),
    )
    monkeypatch.setattr(
        routes_module,
        "read_latest_session_cwd_map",
        lambda codex_home, thread_ids=None, max_age_days=3650: {},
    )

    ensure_db()
    if seed:
        _seed_data()


def _assert_paginated(payload: dict):
    assert set(payload.keys()) >= {"total", "limit", "offset", "items"}
    assert isinstance(payload["total"], int)
    assert isinstance(payload["limit"], int)
    assert isinstance(payload["offset"], int)
    assert isinstance(payload["items"], list)


def _new_client():
    return TestClient(app)


def test_health_refresh_kpis_timeseries_models_mix_endpoints(tmp_path: Path, monkeypatch):
    _configure_env(tmp_path, monkeypatch, seed=True)
    with _new_client() as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        refresh = client.post("/api/refresh")
        assert refresh.status_code == 200
        assert refresh.json() == {"run_id": "run-refresh-1", "status": "success"}

        kpis = client.get("/api/kpis?from=2026-04-10&to=2026-04-14&include_silent=true")
        assert kpis.status_code == 200
        assert kpis.json()["total_threads"] >= 1
        kpis_filtered = client.get(
            "/api/kpis?from=2026-04-10&to=2026-04-14&project=proj-root&include_silent=false"
        )
        assert kpis_filtered.status_code == 200
        assert kpis_filtered.json()["total_threads"] >= 1

        ts = client.get("/api/timeseries?metric=tokens&grain=day&from=2026-04-10&to=2026-04-14")
        assert ts.status_code == 200
        assert isinstance(ts.json()["points"], list)
        ts_filtered = client.get(
            "/api/timeseries?metric=error_rate&grain=month&from=2026-04-10&to=2026-04-14&project=proj-root&include_silent=false"
        )
        assert ts_filtered.status_code == 200
        assert isinstance(ts_filtered.json()["points"], list)

        mix = client.get("/api/models/mix?project=proj-root")
        assert mix.status_code == 200
        assert isinstance(mix.json()["items"], list)

        mix_filtered = client.get("/api/models/mix?project=proj-root&from=2026-04-10&to=2026-04-14")
        assert mix_filtered.status_code == 200


def test_events_websocket_receives_refresh_lifecycle(tmp_path: Path, monkeypatch):
    _configure_env(tmp_path, monkeypatch, seed=True)
    with _new_client() as client:
        with client.websocket_connect("/api/events/ws") as websocket:
            first = websocket.receive_json()
            assert first["event_type"] == "refresh_status"
            assert first["status"] == "connected"

            refresh = client.post("/api/refresh")
            assert refresh.status_code == 200

            started = websocket.receive_json()
            completed = websocket.receive_json()

            assert started["event_type"] == "refresh_started"
            assert completed["event_type"] == "refresh_completed"
            assert completed["status"] == "success"
            assert completed["run_id"] == "run-refresh-1"


def test_projects_and_project_threads_paginated_contract(tmp_path: Path, monkeypatch):
    _configure_env(tmp_path, monkeypatch, seed=True)
    with _new_client() as client:
        projects = client.get("/api/projects?limit=1&offset=0")
        assert projects.status_code == 200
        _assert_paginated(projects.json())
        assert projects.json()["limit"] == 1
        assert len(projects.json()["items"]) <= 1

        project_threads = client.get("/api/projects/proj-root/threads?sort=updated&limit=1&offset=0")
        assert project_threads.status_code == 200
        _assert_paginated(project_threads.json())
        assert project_threads.json()["limit"] == 1
        assert len(project_threads.json()["items"]) <= 1
        project_threads_filtered = client.get(
            "/api/projects/proj-root/threads?sort=tokens&include_silent=false&from=2026-04-10&to=2026-04-14&limit=5&offset=0"
        )
        assert project_threads_filtered.status_code == 200
        _assert_paginated(project_threads_filtered.json())

        invalid = client.get("/api/projects/proj-root/threads?limit=0")
        assert invalid.status_code == 422

        projects_filtered = client.get("/api/projects?include_silent=false&limit=2&offset=0")
        assert projects_filtered.status_code == 200
        _assert_paginated(projects_filtered.json())


def test_threads_and_thread_detail_contract_and_conflicts(tmp_path: Path, monkeypatch):
    _configure_env(tmp_path, monkeypatch, seed=True)
    monkeypatch.setattr(
        routes_module,
        "read_latest_session_cwd_map",
        lambda codex_home, thread_ids=None, max_age_days=3650: {"t-root": "/Users/<user>/code/symphony/.symphony/workspaces/NIE-12"},
    )
    with _new_client() as client:
        by_project_name = client.get("/api/threads?project_name=SYMPHONY&limit=10&sort=updated&direction=desc")
        assert by_project_name.status_code == 200
        _assert_paginated(by_project_name.json())
        for row in by_project_name.json()["items"]:
            assert row["project_name"].lower() == "symphony"
            assert "session_directory" in row
        by_project_filtered = client.get(
            "/api/threads?project=proj-root&min_tokens=0&max_tokens=2000&min_turns=0&max_turns=10&sort=tokens&direction=asc"
        )
        assert by_project_filtered.status_code == 200
        _assert_paginated(by_project_filtered.json())
        for row in by_project_filtered.json()["items"]:
            assert row["project_id"] == "proj-root"

        conflict = client.get("/api/threads?project=proj-root&project_name=symphony")
        assert conflict.status_code == 400

        detail = client.get("/api/threads/t-root")
        assert detail.status_code == 200
        body = detail.json()
        assert body["thread"]["thread_id"] == "t-root"
        assert body["thread"]["session_directory"] == "/Users/<user>/code/symphony/.symphony/workspaces/NIE-12"
        assert "transcript" in body["thread"]
        assert isinstance(body["timeline"], list)

        denied = client.get("/api/threads/t-root?include_unredacted=true")
        assert denied.status_code == 403

        filtered_out = client.get("/api/threads/t-silent?include_silent=false")
        assert filtered_out.status_code == 404
        missing = client.get("/api/threads/does-not-exist")
        assert missing.status_code == 404


def test_search_messages_endpoint_fuzzy_filters_and_conflicts(tmp_path: Path, monkeypatch):
    _configure_env(tmp_path, monkeypatch, seed=True)
    with _new_client() as client:
        basic = client.get("/api/search/messages?q=workflow&limit=20&offset=0")
        assert basic.status_code == 200
        _assert_paginated(basic.json())
        assert len(basic.json()["items"]) >= 1
        assert all("score" in row for row in basic.json()["items"])
        assert all("snippet" in row for row in basic.json()["items"])

        stemmed = client.get("/api/search/messages?q=implements&limit=20")
        assert stemmed.status_code == 200
        assert any(row["thread_id"] == "t-root" for row in stemmed.json()["items"])

        prefix_partial = client.get("/api/search/messages?q=elicitat&limit=20")
        assert prefix_partial.status_code == 200
        assert any(row["thread_id"] in {"t-root", "t-wt", "t-silent"} for row in prefix_partial.json()["items"])

        fuzzy = client.get("/api/search/messages?q=wrkflow&limit=20")
        assert fuzzy.status_code == 200
        assert any(row["thread_id"] in {"t-root", "t-wt"} for row in fuzzy.json()["items"])

        role_filtered = client.get("/api/search/messages?q=workflow&role=user&limit=20")
        assert role_filtered.status_code == 200
        assert all(row["role"] == "user" for row in role_filtered.json()["items"])

        by_project_name = client.get("/api/search/messages?q=workflow&project_name=SYMPHONY")
        assert by_project_name.status_code == 200
        assert all(row["project_name"].lower() == "symphony" for row in by_project_name.json()["items"])

        include_silent_false = client.get("/api/search/messages?q=silent&include_silent=false")
        assert include_silent_false.status_code == 200
        assert include_silent_false.json()["total"] == 0

        paged = client.get("/api/search/messages?q=workflow&limit=1&offset=1")
        assert paged.status_code == 200
        assert paged.json()["limit"] == 1
        assert paged.json()["offset"] == 1

        conflict = client.get("/api/search/messages?q=workflow&project=proj-root&project_name=symphony")
        assert conflict.status_code == 400

        too_short = client.get("/api/search/messages?q=a")
        assert too_short.status_code in {400, 422}


def test_search_messages_recall_not_limited_by_page_size(tmp_path: Path, monkeypatch):
    _configure_env(tmp_path, monkeypatch, seed=True)
    with get_connection() as con:
        # Add many newer lexical matches so sparse terms must still be found regardless of limit.
        for index in range(0, 2600):
            con.execute(
                """
                INSERT INTO fact_thread_messages(
                  message_id, thread_id, project_id, project_name, session_directory, message_timestamp, role,
                  text_unredacted, text_normalized, text_stemmed
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    f"m-bulk-{index}",
                    "t-root",
                    "proj-root",
                    "symphony",
                    "/Users/<user>/code/symphony",
                    f"2026-04-15 10:{index % 60:02d}:{index % 60:02d}",
                    "assistant",
                    f"workflow bulk message {index}",
                    f"workflow bulk message {index}",
                    f"workflow bulk message {index}",
                ],
            )
        con.execute(
            """
            INSERT INTO fact_thread_messages(
              message_id, thread_id, project_id, project_name, session_directory, message_timestamp, role,
              text_unredacted, text_normalized, text_stemmed
            )
            VALUES
              ('m-old-elicit', 't-other', 'proj-other', 'atlas', '/Users/<user>/code/atlas',
               '2026-03-01 12:00:00', 'assistant',
               'legacy note about elicit scoring',
               'legacy note about elicit scoring',
               'legacy note about elicit scoring')
            """
        )

    with _new_client() as client:
        small = client.get("/api/search/messages?q=elicit&limit=50&offset=0")
        assert small.status_code == 200
        assert small.json()["total"] >= 1

        large = client.get("/api/search/messages?q=elicit&limit=500&offset=0")
        assert large.status_code == 200
        assert large.json()["total"] == small.json()["total"]
        assert any(row["thread_id"] == "t-other" for row in large.json()["items"])


def test_project_worktrees_contract(tmp_path: Path, monkeypatch):
    _configure_env(tmp_path, monkeypatch, seed=True)
    with _new_client() as client:
        worktrees = client.get("/api/projects/proj-root/worktrees?from=2026-04-10&to=2026-04-14")
        assert worktrees.status_code == 200
        payload = worktrees.json()
        assert payload["project_id"] == "proj-root"
        assert payload["project_name"] == "symphony"
        assert isinstance(payload["worktrees"], list)
        assert "series" in payload

        filtered = client.get("/api/projects/proj-root/worktrees?include_silent=false&from=2026-04-10&to=2026-04-14")
        assert filtered.status_code == 200
        assert isinstance(filtered.json()["worktrees"], list)

        not_found = client.get("/api/projects/does-not-exist/worktrees")
        assert not_found.status_code == 404


def test_pricing_and_billing_endpoints(tmp_path: Path, monkeypatch):
    _configure_env(tmp_path, monkeypatch, seed=True)
    with _new_client() as client:
        snapshots = client.get("/api/pricing/snapshots")
        assert snapshots.status_code == 200
        snap_payload = snapshots.json()
        assert isinstance(snap_payload["items"], list)
        assert snap_payload["active_snapshot_id"] == "snap-live"

        snapshot_models = client.get("/api/pricing/snapshots/snap-live/models")
        assert snapshot_models.status_code == 200
        assert isinstance(snapshot_models.json()["items"], list)

        snapshot_missing = client.get("/api/pricing/snapshots/does-not-exist/models")
        assert snapshot_missing.status_code == 404

        timeline = client.get("/api/pricing/model-timeline?model=gpt-5.3-codex")
        assert timeline.status_code == 200
        assert isinstance(timeline.json()["items"], list)

        diagnostics = client.get("/api/pricing/cost-diagnostics")
        assert diagnostics.status_code == 200
        assert "summary" in diagnostics.json()

        backfill = client.post("/api/pricing/backfill")
        assert backfill.status_code == 200
        assert backfill.json()["status"] == "success"
        assert backfill.json()["rows_updated"] == 7

        billing = client.post(
            "/api/billing/import",
            files={"file": ("billing.csv", "period_start,period_end,amount_usd\n2026-04-01,2026-04-30,1.0\n", "text/csv")},
        )
        assert billing.status_code == 200
        assert billing.json() == {"import_id": "import-1", "status": "success"}

        billing_missing_name = client.post("/api/billing/import", files={"file": ("", "x", "text/csv")})
        assert billing_missing_name.status_code == 422


def test_workflow_diagnostics_endpoint(tmp_path: Path, monkeypatch):
    _configure_env(tmp_path, monkeypatch, seed=True)
    with _new_client() as client:
        diagnostics = client.get(
            "/api/diagnostics/workflow/stalled-threads?project_name=symphony&include_silent=false&limit=20&offset=0"
        )
        assert diagnostics.status_code == 200
        payload = diagnostics.json()
        _assert_paginated(payload)
        assert payload["limit"] == 20

        rows = payload["items"]
        by_thread = {row["thread_id"]: row for row in rows}
        assert by_thread["t-wt"]["classification"] == "stalled_question_loop"
        assert by_thread["t-wt"]["assistant_question_streak"] >= 2
        assert by_thread["t-wt"]["has_tool_execution_signal"] is False
        assert by_thread["t-root"]["has_apply_patch_signal"] is True

        conflict = client.get("/api/diagnostics/workflow/stalled-threads?project=proj-root&project_name=symphony")
        assert conflict.status_code == 400


def test_empty_state_collections(tmp_path: Path, monkeypatch):
    _configure_env(tmp_path, monkeypatch, seed=False)
    with _new_client() as client:
        projects = client.get("/api/projects")
        assert projects.status_code == 200
        assert projects.json()["total"] == 0
        assert projects.json()["items"] == []

        threads = client.get("/api/threads")
        assert threads.status_code == 200
        assert threads.json()["total"] == 0
        assert threads.json()["items"] == []

        stalled = client.get("/api/diagnostics/workflow/stalled-threads")
        assert stalled.status_code == 200
        assert stalled.json()["total"] == 0
        assert stalled.json()["items"] == []

        snapshots = client.get("/api/pricing/snapshots")
        assert snapshots.status_code == 200
        assert snapshots.json()["active_snapshot_id"] is None
        assert snapshots.json()["items"] == []


def test_route_helper_branches_and_diagnostics_classification():
    assert routes_module._is_local_request(SimpleNamespace(client=None)) is False
    assert routes_module._text_excerpt("x" * 400).endswith("…")
    assert routes_module._is_question_like("") is False
    assert routes_module._is_question_like("Could you take a look") is True

    diag = routes_module._workflow_diagnostics_from_transcript(
        {
            "items": [
                {"role": "assistant", "text_redacted": 123},
                {"role": "assistant", "text_redacted": "Would you like to proceed?"},
                {"role": "assistant", "text_redacted": "Could you confirm?"},
            ]
        }
    )
    assert diag["classification"] == "stalled_question_loop"
    assert diag["assistant_question_streak"] >= 2

    healthy = routes_module._workflow_diagnostics_from_transcript(
        {
            "items": [
                {"role": "assistant", "text_redacted": "Running apply_patch and uv run pytest."},
            ]
        }
    )
    assert healthy["classification"] == "healthy_or_unknown"


def test_project_worktree_series_empty_branch():
    series = routes_module._project_worktree_series([], None, None, True)
    assert series["tokens"]["total"] == []
    assert series["estimated_cost"]["total"] == []


@pytest.mark.asyncio
async def test_billing_import_missing_filename_guard():
    file = UploadFile(filename="", file=io.BytesIO(b"body"))
    with pytest.raises(HTTPException) as exc_info:
        await routes_module.billing_import(file=file)
    assert exc_info.value.status_code == 400
