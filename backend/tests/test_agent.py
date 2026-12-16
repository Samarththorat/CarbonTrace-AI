import pytest
from fastapi.testclient import TestClient

from app.database import users as user_store
from app.database.memory import memory_db
from app.main import app


@pytest.fixture
def client(monkeypatch):
    memory_db._collections.clear()

    async def memory_user_storage():
        return memory_db.collection("users"), "memory"

    async def memory_collection(name: str):
        return memory_db.collection(name), "memory"

    monkeypatch.setattr(user_store, "get_storage", memory_user_storage)
    monkeypatch.setattr(user_store, "get_collection", memory_collection)
    with TestClient(app) as test_client:
        owner = test_client.post(
            "/api/auth/register",
            json={
                "name": "Agent Owner",
                "email": "agent-owner@example.com",
                "organization": "Agent Org",
                "password": "secure-password-123",
            },
        )
        assert owner.status_code == 201
        yield test_client, {"Authorization": f"Bearer {owner.json()['access_token']}"}


def test_agent_registers_and_ingests_tenant_scoped_telemetry(client):
    api, owner_headers = client
    registration = api.post(
        "/api/agent/register",
        headers=owner_headers,
        json={
            "device_id": "device-unique-001",
            "hostname": "WIN-DEV-01",
            "operating_system": "Windows 11",
            "agent_version": "0.1.0",
        },
    )
    assert registration.status_code == 201, registration.text
    token = registration.json()["agent_token"]

    payload = {
        "device_id": "device-unique-001",
        "timestamp": "2026-02-01T10:00:00Z",
        "cpu_utilization_percent": 20,
        "memory_utilization_percent": 55,
        "gpu_utilization_percent": None,
        "uptime_seconds": 3600,
        "idle_seconds": 150,
        "battery_percent": 80,
        "power_source": "ac",
        "cpu_energy_joules": 720000,
        "measurement_type": "measured_cpu_package",
        "processes": [{"name": "python.exe", "cpu_percent": 2, "memory_percent": 1.5}],
    }
    headers = {"X-Agent-Token": token}
    accepted = api.post("/api/agent/telemetry", headers=headers, json=payload)
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["status"] == "accepted"
    assert api.post("/api/agent/telemetry", headers=headers, json=payload).json()["status"] == "duplicate"

    devices = api.get("/api/devices", headers=owner_headers)
    assert devices.status_code == 200
    assert len(devices.json()["devices"]) == 1
    assert "agent_token_hash" not in devices.json()["devices"][0]

    detail = api.get("/api/devices/device-unique-001", headers=owner_headers)
    assert detail.status_code == 200
    history = api.get("/api/devices/device-unique-001/telemetry", headers=owner_headers)
    assert history.status_code == 200
    assert len(history.json()["telemetry"]) == 1
    assert history.json()["telemetry"][0]["measurement_scope"] == "CPU package"

    energy = api.get("/api/analytics/energy", headers=owner_headers).json()
    assert energy["cpu_package_kwh"] == pytest.approx(0.2)
    assert energy["whole_device_energy_kwh"] == 0
    device_analytics = api.get("/api/analytics/devices", headers=owner_headers)
    assert device_analytics.status_code == 200
    assert device_analytics.json()["devices"][0]["device_id"] == "device-unique-001"
    carbon = api.get("/api/analytics/carbon?region=NO-FACTOR", headers=owner_headers).json()
    assert carbon["excluded_cpu_package_record_count"] == 1
    assert carbon["total_kg_co2e"] == 0

    other_user = api.post(
        "/api/auth/register",
        json={
            "name": "Other Tenant",
            "email": "agent-other@example.com",
            "organization": "Other Agent Org",
            "password": "secure-password-123",
        },
    )
    other_headers = {"Authorization": f"Bearer {other_user.json()['access_token']}"}
    assert api.get("/api/devices", headers=other_headers).json()["devices"] == []
    assert api.get("/api/devices/device-unique-001", headers=other_headers).status_code == 404


def test_agent_rejects_missing_or_invalid_device_tokens_and_invalid_payloads(client):
    api, owner_headers = client
    device = {
        "device_id": "device-unique-002",
        "hostname": "WIN-DEV-02",
        "operating_system": "Windows 11",
        "agent_version": "0.1.0",
    }
    registered = api.post("/api/agent/register", headers=owner_headers, json=device)
    assert registered.status_code == 201
    payload = {
        "device_id": device["device_id"],
        "timestamp": "2026-02-01T10:00:00Z",
        "cpu_utilization_percent": 50,
        "memory_utilization_percent": 55,
        "uptime_seconds": 10,
        "power_source": "ac",
        "measurement_type": "unavailable",
    }
    assert api.post("/api/agent/telemetry", json=payload).status_code == 401
    assert api.post("/api/agent/telemetry", headers={"X-Agent-Token": "bad-token"}, json=payload).status_code == 401
    invalid_payload = {**payload, "cpu_utilization_percent": 101}
    assert api.post(
        "/api/agent/telemetry",
        headers={"X-Agent-Token": registered.json()["agent_token"]},
        json=invalid_payload,
    ).status_code == 422
    assert api.get("/api/devices", headers=owner_headers).status_code == 200
