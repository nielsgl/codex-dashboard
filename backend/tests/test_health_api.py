from fastapi.testclient import TestClient

from codex_dashboard_backend.config import settings
from codex_dashboard_backend.main import app


def test_health_endpoint_returns_ok(monkeypatch):
    monkeypatch.setattr(settings, "live_refresh_enabled", False, raising=False)
    monkeypatch.setattr(settings, "scheduler_enabled", False, raising=False)
    with TestClient(app) as client:
        response = client.get('/api/health')
        assert response.status_code == 200
        data = response.json()
        assert data['status'] == 'ok'
        assert data['schema_tables'] > 0
