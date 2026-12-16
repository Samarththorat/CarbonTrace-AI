from fastapi.testclient import TestClient

from app.database import users as user_store
from app.database.memory import memory_db
from app.main import app
from app.services.cloud.cloud_service import CloudService


def test_cloud_provider_interfaces_are_not_configured_and_no_fake_resources(monkeypatch):
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AZURE_TENANT_ID",
                 "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "GOOGLE_APPLICATION_CREDENTIALS"):
        monkeypatch.delenv(name, raising=False)
    service = CloudService()
    statuses = service.statuses()
    assert {item["provider"] for item in statuses} == {"aws", "azure", "gcp"}
    assert all(item["status"] == "not_configured" for item in statuses)
    assert all(service.resources(item["provider"]) == [] for item in statuses)


def test_cloud_status_and_resources_are_authenticated(monkeypatch):
    memory_db._collections.clear()

    async def memory_user_storage():
        return memory_db.collection("users"), "memory"

    async def memory_collection(name: str):
        return memory_db.collection(name), "memory"

    monkeypatch.setattr(user_store, "get_storage", memory_user_storage)
    monkeypatch.setattr(user_store, "get_collection", memory_collection)
    with TestClient(app) as client:
        assert client.get("/api/cloud/status").status_code == 401
        registration = client.post(
            "/api/auth/register",
            json={
                "name": "Cloud Owner",
                "email": "cloud-owner@example.com",
                "organization": "Cloud Org",
                "password": "secure-password-123",
            },
        )
        headers = {"Authorization": f"Bearer {registration.json()['access_token']}"}
        status = client.get("/api/cloud/status", headers=headers)
        assert status.status_code == 200
        assert status.json()["organization_id"]
        assert status.json()["live_discovery"] is False
        resources = client.get("/api/cloud/aws/resources", headers=headers)
        assert resources.status_code == 200
        assert resources.json()["resources"] == []
        assert client.get("/api/cloud/unsupported/resources", headers=headers).status_code == 404
