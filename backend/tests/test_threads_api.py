from fastapi.testclient import TestClient

from codex_dashboard_backend.main import app


client = TestClient(app)


def test_threads_endpoint_returns_paginated_payload_shape():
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
        assert 'project_id' in row
        assert 'project_name' in row
        assert 'updated_at' in row
        assert 'tokens_total' in row
        assert 'chat_turn_events_total' in row
        assert 'cost_usd' in row


def test_threads_endpoint_accepts_server_side_filters():
    response = client.get(
        '/api/threads?from=2026-01-01&to=2026-12-31&min_tokens=1&min_turns=1&sort=tokens&direction=asc&include_silent=false'
    )
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data['items'], list)


def test_thread_detail_unredacted_denied_by_default():
    rows = client.get('/api/threads?limit=1&offset=0').json()['items']
    if not rows:
        return

    thread_id = rows[0]['thread_id']
    response = client.get(f'/api/threads/{thread_id}?include_unredacted=true')
    assert response.status_code == 403
