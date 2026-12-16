from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.database import users as user_store
from app.database.memory import memory_db
from app.main import app
from app.services.anomaly_detection import detect_anomalies
from app.services.recommendation_engine import generate_recommendations


def _record(timestamp: int, energy: float = 10, cpu: float | None = None) -> dict:
    record = {
        "device_id": "workstation-01",
        "timestamp": datetime(2026, 2, timestamp, tzinfo=timezone.utc),
        "energy_kwh": energy,
        "measurement_type": "measured_whole_device",
        "application_name": "build-service",
        "department": "Engineering",
    }
    if cpu is not None:
        record["cpu_utilization_percent"] = cpu
    return record


@pytest.fixture
def api(monkeypatch):
    memory_db._collections.clear()

    async def memory_user_storage():
        return memory_db.collection("users"), "memory"

    async def memory_collection(name: str):
        return memory_db.collection(name), "memory"

    monkeypatch.setattr(user_store, "get_storage", memory_user_storage)
    monkeypatch.setattr(user_store, "get_collection", memory_collection)
    with TestClient(app) as client:
        owner = client.post(
            "/api/auth/register",
            json={
                "name": "Investigation Owner",
                "email": "investigation-owner@example.com",
                "organization": "Investigation Org",
                "password": "secure-password-123",
            },
        )
        assert owner.status_code == 201
        token = owner.json()["access_token"]
        user = next(
            item for item in memory_db._collections["users"]
            if item["email"] == "investigation-owner@example.com"
        )
        yield client, {"Authorization": f"Bearer {token}"}, user


def test_detection_requires_minimum_samples_and_separates_cpu_from_energy():
    insufficient = detect_anomalies(
        [_record(index + 1, energy=10) for index in range(19)],
        [],
        [],
    )
    assert insufficient["anomaly_count"] == 0
    assert insufficient["minimum_statistical_samples"] == 20
    assert insufficient["minimum_isolation_forest_samples"] == 20

    records = [_record(index + 1, energy=10, cpu=20) for index in range(20)]
    records.append(_record(21, energy=100, cpu=98))
    result = detect_anomalies(records, [], [])
    findings = result["investigations"]
    energy = next(
        item for item in findings
        if item["metric"] == "measured_whole_device_energy_kwh"
        and item["resource_type"] == "device"
    )
    cpu = next(item for item in findings if item["metric"] == "cpu_utilization_percent")

    assert energy["observed_value"] == 100
    assert energy["baseline_value"] == 10
    assert energy["deviation_percent"] == 900
    assert energy["supporting_evidence"]["measurement_type"] == "measured_whole_device"
    assert cpu["anomaly_category"] == "utilization"
    assert cpu["unit"] == "percent"
    assert "not a direct energy measurement" in cpu["supporting_evidence"]["interpretation"]


def test_isolation_forest_only_runs_after_minimum_sample_count():
    records = [_record(index + 1, energy=10) for index in range(19)]
    records.append(_record(20, energy=100))
    result = detect_anomalies(records, [], [])
    device_findings = [
        item for item in result["investigations"]
        if item["resource_type"] == "device"
        and item["metric"] == "measured_whole_device_energy_kwh"
    ]
    assert device_findings
    assert all(
        item["supporting_evidence"]["sample_count"] == 20
        for item in device_findings
    )
    assert any(
        "isolation_forest" in item["supporting_evidence"]["detectors"]
        for item in device_findings
    )


def test_investigations_are_persisted_reviewable_and_organization_scoped(api):
    client, headers, owner = api
    records = [_record(index + 1, energy=10) for index in range(20)]
    records.append(_record(21, energy=100))
    for record in records:
        record["organization_id"] = owner["organization_id"]
        record["record_id"] = f"energy-{record['timestamp'].day}"
        memory_db._collections.setdefault("energy_records", []).append(record)

    detection = client.post("/api/investigations/detect", headers=headers, json={})
    assert detection.status_code == 200, detection.text
    assert detection.json()["detected_count"] > 0
    assert detection.json()["stored_count"] == detection.json()["detected_count"]
    repeated = client.post("/api/investigations/detect", headers=headers, json={})
    assert repeated.status_code == 200
    assert repeated.json()["stored_count"] == 0

    summary = client.get("/api/investigations/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["total"] == detection.json()["detected_count"]
    listing = client.get("/api/investigations", headers=headers, params={"device_id": "workstation-01"})
    assert listing.status_code == 200
    investigation = listing.json()["investigations"][0]
    detail_path = f"/api/investigations/{investigation['investigation_id']}"
    assert client.get(detail_path, headers=headers).status_code == 200

    generated = client.post("/api/recommendations/generate", headers=headers)
    assert generated.status_code == 200, generated.text
    assert generated.json()["created_count"] > 0
    recommendation_list = client.get("/api/recommendations", headers=headers)
    assert recommendation_list.status_code == 200
    recommendation = recommendation_list.json()["recommendations"][0]
    if recommendation["category"] == "energy_efficiency":
        assert recommendation["estimated_energy_savings_kwh"] == 90
        assert recommendation["estimated_percentage_reduction"] == 900
    else:
        assert recommendation["estimated_energy_savings_kwh"] is None
    assert recommendation["estimated_carbon_savings_kg_co2e"] is None
    recommendation_path = f"/api/recommendations/{recommendation['recommendation_id']}"
    assert client.get(recommendation_path, headers=headers).status_code == 200
    updated = client.patch(
        recommendation_path + "/status",
        headers=headers,
        json={"status": "in_progress", "note": "Reviewing workload."},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "in_progress"
    assert updated.json()["notes"][0]["note"] == "Reviewing workload."

    reviewed = client.patch(
        detail_path + "/review",
        headers=headers,
        json={"note": "Validated source interval."},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "reviewed"
    assert reviewed.json()["notes"][0]["note"] == "Validated source interval."

    second = client.post(
        "/api/auth/register",
        json={
            "name": "Other Investigation Owner",
            "email": "other-investigation-owner@example.com",
            "organization": "Other Investigation Org",
            "password": "secure-password-123",
        },
    )
    other_headers = {"Authorization": f"Bearer {second.json()['access_token']}"}
    assert client.get("/api/investigations", headers=other_headers).json()["total"] == 0
    assert client.get(detail_path, headers=other_headers).status_code == 404
    assert client.get("/api/recommendations", headers=other_headers).json()["total"] == 0
    assert client.get(recommendation_path, headers=other_headers).status_code == 404


def test_detection_and_review_require_authentication(api):
    client, _, _ = api
    assert client.post("/api/investigations/detect", json={}).status_code == 401
    assert client.get("/api/investigations").status_code == 401
    assert client.get("/api/investigations/summary").status_code == 401


def test_recommendations_are_evidence_based_and_do_not_invent_savings():
    energy = [
        {
            "measurement_type": "measured_whole_device",
            "application_name": "critical-build",
            "energy_kwh": 12,
        },
        {
            "measurement_type": "measured_whole_device",
            "application_name": "reporting",
            "energy_kwh": 4,
        },
    ]
    recommendations = generate_recommendations(energy, [], [])
    application = next(
        item for item in recommendations
        if item["category"] == "application_optimization"
    )
    assert application["affected_resource"]["id"] == "critical-build"
    assert application["supporting_evidence"]["measurement_type"] == "measured_whole_device"
    assert application["estimated_energy_savings_kwh"] is None
    assert application["estimated_carbon_savings_kg_co2e"] is None

    utilization = [
        {
            "device_id": "workstation-01",
            "cpu_utilization_percent": 85,
            "idle_seconds": 500,
        }
        for _ in range(5)
    ]
    idle_recommendation = generate_recommendations([], utilization, [])[0]
    assert idle_recommendation["category"] == "operational_improvements"
    assert idle_recommendation["supporting_evidence"]["energy_inference"] == "none"
