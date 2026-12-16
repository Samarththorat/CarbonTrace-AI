from fastapi.testclient import TestClient

from app.database import users as user_store
from app.database.memory import memory_db
from app.main import app


def _api(monkeypatch):
    memory_db._collections.clear()

    async def memory_user_storage():
        return memory_db.collection("users"), "memory"

    async def memory_collection(name: str):
        return memory_db.collection(name), "memory"

    monkeypatch.setattr(user_store, "get_storage", memory_user_storage)
    monkeypatch.setattr(user_store, "get_collection", memory_collection)
    return TestClient(app)


def test_upload_rejects_wrong_csv_encoding(monkeypatch):
    with _api(monkeypatch) as client:
        registration = client.post(
            "/api/auth/register",
            json={
                "name": "Security Owner",
                "email": "security-owner@example.com",
                "organization": "Security Org",
                "password": "secure-password-123",
            },
        )
        headers = {"Authorization": f"Bearer {registration.json()['access_token']}"}
        response = client.post(
            "/api/uploads",
            headers=headers,
            files={"file": ("invalid.csv", b"\xff\xfe\x00\x00", "text/csv")},
        )
        assert response.status_code == 422
        assert "UTF-8" in response.json()["detail"]


def test_upload_rejects_wrong_xlsx_signature(monkeypatch):
    with _api(monkeypatch) as client:
        registration = client.post(
            "/api/auth/register",
            json={
                "name": "Security Owner",
                "email": "security-owner2@example.com",
                "organization": "Security Org",
                "password": "secure-password-123",
            },
        )
        headers = {"Authorization": f"Bearer {registration.json()['access_token']}"}
        response = client.post(
            "/api/uploads",
            headers=headers,
            files={"file": ("invalid.xlsx", b"not-a-zip", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert response.status_code == 422
        assert "signature" in response.json()["detail"]
