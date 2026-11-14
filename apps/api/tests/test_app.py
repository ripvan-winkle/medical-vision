import pytest
from fastapi.testclient import TestClient

from medical_vision_api.config import Settings
from medical_vision_api.main import create_app


def test_configuration_rejects_missing_and_old_database(monkeypatch):
    monkeypatch.delenv('VISION_DATABASE_URL', raising=False)
    with pytest.raises(ValueError): Settings.from_env()
    monkeypatch.setenv('VISION_DATABASE_URL', 'postgresql+psycopg://x@127.0.0.1/vision_probe')
    with pytest.raises(ValueError): Settings.from_env()

def test_health_and_unavailable_does_not_leak():
    app = create_app(Settings('postgresql+psycopg://x@127.0.0.1:1/vision_app'))
    with TestClient(app) as client:
        assert client.get('/api/health').json() == {'status':'ok'}
        response = client.get('/api/ready')
        assert response.status_code == 503
        assert response.json() == {'status':'unavailable'}


def test_ready_when_database_responds(monkeypatch):
    monkeypatch.setattr('medical_vision_api.routes.is_ready', lambda engine: True)
    with TestClient(create_app(Settings('postgresql+psycopg://x@127.0.0.1:1/vision_app'))) as client:
        assert client.get('/api/ready').json() == {'status':'ready'}


@pytest.mark.parametrize('query', [
    'host=elsewhere', 'hostaddr=192.0.2.1', 'port=5439',
    'dbname=other', 'service=external', 'options=-c%20search_path%3Devil',
])
def test_connection_override_query_rejected(monkeypatch, query):
    monkeypatch.delenv('VISION_DATABASE_PASSWORD_FILE', raising=False)
    monkeypatch.setenv('VISION_DATABASE_URL', f'postgresql+psycopg://x@127.0.0.1/vision_app?{query}')
    with pytest.raises(ValueError, match='Invalid database configuration'):
        Settings.from_env()
