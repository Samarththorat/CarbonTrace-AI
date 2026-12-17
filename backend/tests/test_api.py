import asyncio
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pymongo.errors import ServerSelectionTimeoutError

from app.config import Settings, settings
from app.database import users as user_store
from app.database.memory import memory_db
from app.main import SensitiveEndpointRateLimitMiddleware, app
from app.utils.security import create_access_token, decode_access_token, verify_password


@pytest.fixture
def client(monkeypatch):
    memory_db._collections.clear()

    async def use_memory_storage():
        return memory_db.collection("users"), "memory"

    async def use_memory_collection(name: str):
        return memory_db.collection(name), "memory"

    monkeypatch.setattr(user_store, "get_storage", use_memory_storage)
    monkeypatch.setattr(user_store, "get_collection", use_memory_collection)
    with TestClient(app) as test_client:
        yield test_client


def register(client: TestClient, email: str = "admin@example.com") -> dict:
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Demo Admin",
            "email": email,
            "organization": "CarbonTrace Labs",
            "password": "secure-password-123",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_health_discloses_volatile_development_storage(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "degraded",
        "service": settings.app_name,
        "storage": "memory",
        "persistent": False,
        "database": "unavailable",
        "gemini": "not_configured",
        "cloud": "not_configured",
    }


def test_register_login_and_current_user(client: TestClient):
    registration = register(client)
    assert registration["user"]["email"] == "admin@example.com"
    assert "password_hash" not in registration["user"]
    record = next(
        user for user in memory_db._collections["users"]
        if user["email"] == "admin@example.com"
    )
    assert record["password_hash"] != "secure-password-123"
    assert verify_password("secure-password-123", record["password_hash"])
    assert not verify_password("incorrect-password", record["password_hash"])

    login_response = client.post(
        "/api/auth/login",
        json={"email": "ADMIN@example.com", "password": "secure-password-123"},
    )
    assert login_response.status_code == 200
    assert login_response.json()["user"]["id"] == registration["user"]["id"]
    claims = decode_access_token(login_response.json()["access_token"])
    assert claims["sub"] == registration["user"]["id"]
    assert claims["org"] == record["organization_id"]

    profile = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {login_response.json()['access_token']}"},
    )
    assert profile.status_code == 200
    assert profile.json()["organization"] == "CarbonTrace Labs"


def test_duplicate_registration_and_invalid_password_are_rejected(client: TestClient):
    register(client)
    duplicate = client.post(
        "/api/auth/register",
        json={
            "name": "Second Admin",
            "email": "admin@example.com",
            "organization": "Another Org",
            "password": "secure-password-123",
        },
    )
    invalid_login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "wrong-password"},
    )

    assert duplicate.status_code == 409
    assert invalid_login.status_code == 401


def test_dashboard_requires_valid_token_and_matching_organization(client: TestClient):
    registration = register(client)
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/auth/me").status_code == 401

    token = registration["access_token"]
    allowed = client.get("/api/dashboard", headers={"Authorization": f"Bearer {token}"})
    assert allowed.status_code == 200
    dashboard = allowed.json()
    assert dashboard["demo"] is False
    assert dashboard["data_source"].startswith("No imported")
    assert dashboard["kpis"]["energy_kwh"] is None
    assert dashboard["kpis"]["carbon_kg"] is None
    assert dashboard["kpis"]["potential_savings_kwh"] is None
    assert dashboard["kpis"]["green_score"] is None
    assert dashboard["kpis"]["devices"] == 0
    assert dashboard["kpis"]["anomalies"] == 0
    assert dashboard["energy_trend"] == []
    assert dashboard["devices"] == []

    invalid_token_headers = {"Authorization": "Bearer not.a.valid.token"}
    assert client.get("/api/auth/me", headers=invalid_token_headers).status_code == 401
    assert client.get("/api/dashboard", headers=invalid_token_headers).status_code == 401

    wrong_org_token = create_access_token(registration["user"]["id"], "another-organization")
    denied = client.get(
        "/api/dashboard",
        headers={"Authorization": f"Bearer {wrong_org_token}"},
    )
    assert denied.status_code == 401


def test_dashboard_uses_only_real_tenant_data_and_keeps_energy_scopes_separate(client: TestClient):
    registration = register(client, "dashboard-data@example.com")
    user_record = next(
        user for user in memory_db._collections["users"]
        if user["email"] == "dashboard-data@example.com"
    )
    organization_id = user_record["organization_id"]
    timestamp = datetime(2026, 12, 1, tzinfo=timezone.utc)
    memory_db._collections["energy_records"] = [
        {
            "organization_id": organization_id,
            "record_id": "measured-dashboard-record",
            "device_id": "dashboard-device",
            "device_name": "Dashboard device",
            "department": "Engineering",
            "timestamp": timestamp,
            "energy_kwh": 2.0,
            "measurement_type": "measured_whole_device",
        },
        {
            "organization_id": organization_id,
            "record_id": "estimated-dashboard-record",
            "device_id": "dashboard-device",
            "device_name": "Dashboard device",
            "department": "Engineering",
            "timestamp": timestamp,
            "energy_kwh": 3.0,
            "measurement_type": "estimated_whole_device",
        },
        {
            "organization_id": "another-organization",
            "record_id": "other-tenant-dashboard-record",
            "device_id": "private-device",
            "timestamp": timestamp,
            "energy_kwh": 900.0,
            "measurement_type": "measured_whole_device",
        },
    ]
    memory_db._collections["investigations"] = [
        {"organization_id": organization_id, "investigation_id": "owned-finding"},
        {"organization_id": "another-organization", "investigation_id": "private-finding"},
    ]
    memory_db._collections["recommendations"] = [
        {
            "organization_id": organization_id,
            "recommendation_id": "owned-recommendation",
            "status": "open",
            "estimated_energy_savings_kwh": 0.5,
            "estimated_carbon_savings_kg_co2e": 0.2,
        },
        {
            "organization_id": organization_id,
            "recommendation_id": "completed-recommendation",
            "status": "completed",
            "estimated_energy_savings_kwh": 1000,
        },
        {
            "organization_id": "another-organization",
            "recommendation_id": "private-recommendation",
            "status": "open",
            "estimated_energy_savings_kwh": 1000,
        },
    ]
    response = client.get(
        "/api/dashboard",
        headers={"Authorization": f"Bearer {registration['access_token']}"},
    )

    assert response.status_code == 200, response.text
    dashboard = response.json()
    assert dashboard["demo"] is False
    assert dashboard["kpis"]["energy_kwh"] == 5.0
    assert dashboard["kpis"]["measured_energy_kwh"] == 2.0
    assert dashboard["kpis"]["estimated_energy_kwh"] == 3.0
    assert dashboard["kpis"]["carbon_kg"] is None
    assert dashboard["kpis"]["anomalies"] == 1
    assert dashboard["kpis"]["potential_savings_kwh"] == 0.5
    assert dashboard["kpis"]["potential_carbon_savings_kg"] == 0.2
    assert dashboard["energy_trend"] == [{
        "date": "2026-12-01",
        "measured_whole_device_kwh": 2.0,
        "estimated_whole_device_kwh": 3.0,
    }]
    assert [item["investigation_id"] for item in dashboard["findings"]] == ["owned-finding"]
    assert [item["recommendation_id"] for item in dashboard["recommendations"]] == [
        "owned-recommendation",
    ]


def test_production_storage_does_not_fall_back_to_memory(monkeypatch):
    class UnavailableAdmin:
        async def command(self, _command):
            assert _command == "ping"
            raise ServerSelectionTimeoutError("MongoDB unavailable")

    class UnavailableClient:
        admin = UnavailableAdmin()

    monkeypatch.setattr(user_store, "client", UnavailableClient())
    monkeypatch.setattr(settings, "environment", "production")

    with pytest.raises(user_store.StorageUnavailableError):
        asyncio.run(user_store.get_storage())


def test_development_storage_uses_memory_when_mongodb_is_unavailable(monkeypatch):
    class UnavailableAdmin:
        async def command(self, _command):
            assert _command == "ping"
            raise ServerSelectionTimeoutError("MongoDB unavailable")

    class UnavailableClient:
        admin = UnavailableAdmin()

    monkeypatch.setattr(user_store, "client", UnavailableClient())
    monkeypatch.setattr(settings, "environment", "development")

    collection, mode = asyncio.run(user_store.get_storage())
    assert mode == "memory"
    assert collection.name == "users"


def test_non_development_requires_strong_jwt_secret():
    with pytest.raises(ValidationError):
        Settings(environment="production", secret_key="short-secret")


def test_storage_errors_return_service_unavailable(client: TestClient, monkeypatch):
    async def unavailable_storage():
        raise user_store.StorageUnavailableError

    monkeypatch.setattr(user_store, "get_storage", unavailable_storage)
    token = create_access_token("missing-user", "missing-org")
    auth_headers = {"Authorization": f"Bearer {token}"}

    register_response = client.post(
        "/api/auth/register",
        json={
            "name": "Storage Error",
            "email": "storage-error@example.com",
            "organization": "CarbonTrace Labs",
            "password": "secure-password-123",
        },
    )
    login_response = client.post(
        "/api/auth/login",
        json={"email": "storage-error@example.com", "password": "secure-password-123"},
    )

    assert register_response.status_code == 503
    assert login_response.status_code == 503
    assert client.get("/api/auth/me", headers=auth_headers).status_code == 503
    assert client.get("/api/dashboard", headers=auth_headers).status_code == 503
    assert client.get("/api/health").status_code == 503


def test_registration_input_validation(client: TestClient):
    response = client.post(
        "/api/auth/register",
        json={
            "name": "A",
            "email": "not-an-email",
            "organization": "X",
            "password": "short",
        },
    )
    assert response.status_code == 422


def test_registration_rejects_passwords_over_bcrypt_byte_limit(client: TestClient):
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Long Password",
            "email": "long-password@example.com",
            "organization": "CarbonTrace Labs",
            "password": "é" * 37,
        },
    )
    assert response.status_code == 422


def test_untrusted_forwarded_for_cannot_bypass_sensitive_route_rate_limit(monkeypatch):
    isolated_app = FastAPI()
    isolated_app.add_middleware(SensitiveEndpointRateLimitMiddleware)

    @isolated_app.post("/api/auth/login")
    async def limited_login():
        return {"ok": True}

    monkeypatch.setattr(settings, "rate_limit_auth_per_minute", 1)
    with TestClient(isolated_app) as client:
        first = client.post(
            "/api/auth/login",
            headers={"X-Forwarded-For": "203.0.113.1"},
        )
        second = client.post(
            "/api/auth/login",
            headers={"X-Forwarded-For": "203.0.113.2"},
        )

    assert first.status_code == 200
    assert second.status_code == 429
