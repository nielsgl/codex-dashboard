from pathlib import Path

from fastapi.testclient import TestClient

from codex_dashboard_backend.config import settings
from codex_dashboard_backend.main import app


def _client(monkeypatch, tmp_path: Path):
    app_data_dir = tmp_path / "app-data"
    codex_home = tmp_path / "codex-home"
    app_data_dir.mkdir(parents=True, exist_ok=True)
    codex_home.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(settings, "duckdb_path", app_data_dir / "analytics.duckdb", raising=False)
    monkeypatch.setattr(settings, "app_data_dir", app_data_dir, raising=False)
    monkeypatch.setattr(settings, "codex_home", codex_home, raising=False)
    monkeypatch.setattr(settings, "live_refresh_enabled", False, raising=False)
    monkeypatch.setattr(settings, "scheduler_enabled", False, raising=False)
    return TestClient(app)


def test_threads_endpoint_returns_paginated_payload_shape(monkeypatch, tmp_path: Path):
    with _client(monkeypatch, tmp_path) as client:
        response = client.get('/api/threads?limit=25&offset=0&sort=updated&direction=desc')
    assert response.status_code == 200

    data = response.json()
    assert set(data.keys()) == {'total', 'limit', 'offset', 'items'}
    assert isinstance(data['total'], int)
    assert data['limit'] == 25
    assert data['offset'] == 0
    assert isinstance(data['items'], list)

    if data['items']:
        row = data['items'][0]
        assert 'thread_id' in row
        assert 'session_directory' in row
        assert 'project_id' in row
        assert 'project_name' in row
        assert 'updated_at' in row
        assert 'tokens_total' in row
        assert 'chat_turn_events_total' in row
        assert 'cost_usd' in row


def test_threads_endpoint_accepts_server_side_filters(monkeypatch, tmp_path: Path):
    with _client(monkeypatch, tmp_path) as client:
        response = client.get(
            '/api/threads?from=2026-01-01&to=2026-12-31&min_tokens=1&min_turns=1&sort=tokens&direction=asc&include_silent=false'
        )
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data['items'], list)


def test_threads_endpoint_filters_by_project_name_case_insensitive(monkeypatch, tmp_path: Path):
    with _client(monkeypatch, tmp_path) as client:
        base = client.get('/api/threads?limit=1&offset=0')
    assert base.status_code == 200
    items = base.json()['items']
    if not items:
        return

    project_name = items[0]['project_name']
    response = client.get('/api/threads', params={'project_name': project_name.upper(), 'limit': 100})
    assert response.status_code == 200

    filtered = response.json()['items']
    for row in filtered:
        assert row['project_name'].lower() == project_name.lower()


def test_threads_endpoint_project_name_filter_spans_matching_project_ids(monkeypatch, tmp_path: Path):
    with _client(monkeypatch, tmp_path) as client:
        project_groups = client.get('/api/projects').json()['items']
    if not project_groups:
        return

    candidate = None
    for group in project_groups:
        if len(group.get('worktrees', [])) > 1:
            candidate = group
            break
    if candidate is None:
        return

    response = client.get('/api/threads', params={'project_name': candidate['project_name'], 'limit': 500})
    assert response.status_code == 200
    rows = response.json()['items']
    if not rows:
        return

    ids = {row['project_id'] for row in rows}
    expected_ids = {tree['project_id'] for tree in candidate['worktrees']}
    assert ids.issubset(expected_ids)


def test_threads_endpoint_rejects_project_and_project_name_together(monkeypatch, tmp_path: Path):
    with _client(monkeypatch, tmp_path) as client:
        rows = client.get('/api/threads?limit=1&offset=0').json()['items']
    if not rows:
        return

    row = rows[0]
    response = client.get('/api/threads', params={'project': row['project_id'], 'project_name': row['project_name']})
    assert response.status_code == 400
    assert "either 'project' or 'project_name'" in response.json()['detail']


def test_thread_detail_unredacted_denied_by_default(monkeypatch, tmp_path: Path):
    with _client(monkeypatch, tmp_path) as client:
        rows = client.get('/api/threads?limit=1&offset=0').json()['items']
    if not rows:
        return

    thread_id = rows[0]['thread_id']
    response = client.get(f'/api/threads/{thread_id}?include_unredacted=true')
    assert response.status_code == 403
