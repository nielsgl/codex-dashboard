from fastapi.testclient import TestClient

from codex_dashboard_backend.main import app


client = TestClient(app)


def test_health_endpoint_returns_ok():
    response = client.get('/api/health')
    assert response.status_code == 200
    data = response.json()
    assert data['status'] == 'ok'
    assert data['schema_tables'] > 0
