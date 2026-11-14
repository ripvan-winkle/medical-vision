from fastapi.testclient import TestClient

from medical_vision_api.config import Settings
from medical_vision_api.main import create_app


def test_unauthenticated_user_management_is_denied():
    with TestClient(
        create_app(Settings("postgresql+psycopg://x@127.0.0.1:1/vision_app"))
    ) as client:
        response = client.get("/api/users")
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"
        response = client.post(
            "/api/auth/login",
            headers={"Origin": "http://evil.invalid"},
            json={"username": "example", "password": "anything"},
        )
        assert response.status_code == 403
        assert response.headers["cache-control"] == "no-store"
        response = client.post(
            "/api/auth/login",
            headers={"Origin": "http://127.0.0.1:15173"},
            json={"username": "example", "password": ""},
        )
        assert response.status_code == 422 and "input" not in response.text
        assert response.headers["cache-control"] == "no-store"
