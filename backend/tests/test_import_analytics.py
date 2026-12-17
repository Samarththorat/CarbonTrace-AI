from io import BytesIO
from datetime import datetime, timezone

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.database import users as user_store
from app.database.memory import memory_db
from app.main import app
from app.services.analytics import carbon_summary, energy_summary
from app.services.import_processor import detect_mapping, standardize_dataframe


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
        registration = client.post(
            "/api/auth/register",
            json={
                "name": "Import Admin",
                "email": "import-admin@example.com",
                "organization": "Import Test Org",
                "password": "secure-password-123",
            },
        )
        assert registration.status_code == 201
        yield client, {"Authorization": f"Bearer {registration.json()['access_token']}"}


def _upload_csv(client: TestClient, headers: dict, content: bytes):
    return client.post(
        "/api/uploads",
        headers=headers,
        files={"file": ("energy.csv", content, "text/csv")},
    )


def test_empty_upload_is_rejected_without_staging_file(api):
    client, headers = api

    response = _upload_csv(client, headers, b"")

    assert response.status_code == 422
    assert response.json()["detail"] == "The uploaded file is empty."
    assert client.get("/api/uploads", headers=headers).json()["uploads"] == []


def test_csv_import_preview_validation_duplicates_and_carbon(api):
    client, headers = api
    content = (
        "Device ID,Timestamp,Energy Wh,Application Name,CPU Usage Percent,Department\n"
        "D-001,2026-01-02T00:00:00Z,100,Build,25,Engineering\n"
        "D-001,2026-01-02T00:00:00Z,100,Build,25,Engineering\n"
    ).encode()
    uploaded = _upload_csv(client, headers, content)
    assert uploaded.status_code == 201, uploaded.text
    upload_id = uploaded.json()["upload_id"]
    assert uploaded.json()["sheet_names"] == ["CSV"]

    preview = client.post(f"/api/uploads/{upload_id}/preview", headers=headers, json={"limit": 1})
    assert preview.status_code == 200
    assert preview.json()["detected_mapping"]["energy_wh"] == "Energy Wh"
    assert len(preview.json()["preview"]) == 1

    validation = client.post(
        f"/api/uploads/{upload_id}/validate",
        headers=headers,
        json={"measurement_type_default": "measured_whole_device"},
    )
    assert validation.status_code == 200, validation.text
    assert validation.json()["row_count"] == 2
    assert validation.json()["duplicate_count"] == 1
    assert validation.json()["importable_count"] == 1

    confirmed = client.post(f"/api/uploads/{upload_id}/confirm", headers=headers, json={})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["imported_count"] == 1
    assert confirmed.json()["duplicate_count"] == 1
    assert client.post(f"/api/uploads/{upload_id}/confirm", headers=headers, json={}).json() == confirmed.json()

    energy = client.get("/api/analytics/energy", headers=headers)
    assert energy.status_code == 200
    assert energy.json()["measured_whole_device_kwh"] == pytest.approx(0.1)
    assert energy.json()["cpu_package_kwh"] == 0
    devices = client.get("/api/analytics/devices", headers=headers)
    assert devices.status_code == 200
    assert devices.json()["record_count"] == 1
    applications = client.get("/api/analytics/applications", headers=headers)
    assert applications.status_code == 200
    assert applications.json()["applications"][0]["application_name"] == "Build"
    trends = client.get("/api/analytics/trends", headers=headers)
    assert trends.status_code == 200
    assert trends.json()["daily"][0]["measured_whole_device_kwh"] == pytest.approx(0.1)

    carbon_before_factor = client.get("/api/analytics/carbon?region=TEST-REGION", headers=headers)
    assert carbon_before_factor.status_code == 200
    assert carbon_before_factor.json()["status"] == "missing_factor"
    assert carbon_before_factor.json()["measured_kg_co2e"] == 0

    factor = client.post(
        "/api/analytics/emission-factors",
        headers=headers,
        json={
            "region": "TEST-REGION",
            "grams_co2e_per_kwh": 675,
            "source": "Test factor source",
            "effective_from": "2025-01-01T00:00:00Z",
            "methodology": "Test methodology",
        },
    )
    assert factor.status_code == 200, factor.text
    carbon = client.get("/api/analytics/carbon?region=TEST-REGION", headers=headers)
    assert carbon.status_code == 200
    assert carbon.json()["measured_kg_co2e"] == pytest.approx(0.0675)
    assert carbon.json()["factors_used"][0]["source"] == "Test factor source"
    snapshot = client.post("/api/analytics/carbon/recalculate?region=TEST-REGION", headers=headers)
    assert snapshot.status_code == 200
    assert len(memory_db._collections["carbon_records"]) == 1
    assert client.get("/api/uploads/history/list", headers=headers).json()["imports"][0]["upload_id"] == upload_id


def test_analytics_filters_by_date_device_and_department_within_organization(api):
    client, headers = api
    organization_id = memory_db._collections["users"][0]["organization_id"]
    timestamp = datetime(2026, 1, 2, 12, tzinfo=timezone.utc)
    memory_db._collections["energy_records"] = [
        {
            "organization_id": organization_id,
            "record_id": "engineering-device-one",
            "device_id": "device-1",
            "device_name": "Server one",
            "department": "Engineering",
            "timestamp": timestamp,
            "energy_kwh": 1.5,
            "measurement_type": "measured_whole_device",
        },
        {
            "organization_id": organization_id,
            "record_id": "sales-device-one",
            "device_id": "device-1",
            "device_name": "Server one",
            "department": "Sales",
            "timestamp": timestamp,
            "energy_kwh": 5,
            "measurement_type": "measured_whole_device",
        },
        {
            "organization_id": organization_id,
            "record_id": "engineering-device-two",
            "device_id": "device-2",
            "device_name": "Server two",
            "department": "Engineering",
            "timestamp": timestamp,
            "energy_kwh": 10,
            "measurement_type": "estimated_whole_device",
        },
        {
            "organization_id": organization_id,
            "record_id": "outside-period",
            "device_id": "device-1",
            "device_name": "Server one",
            "department": "Engineering",
            "timestamp": datetime(2025, 12, 31, tzinfo=timezone.utc),
            "energy_kwh": 40,
            "measurement_type": "measured_whole_device",
        },
        {
            "organization_id": "another-organization",
            "record_id": "other-tenant-record",
            "device_id": "device-1",
            "device_name": "Server one",
            "department": "Engineering",
            "timestamp": timestamp,
            "energy_kwh": 500,
            "measurement_type": "measured_whole_device",
        },
    ]
    memory_db._collections["emission_factors"] = [{
        "_id": "test-factor",
        "organization_id": organization_id,
        "region": "TEST-REGION",
        "grams_co2e_per_kwh": 675,
        "effective_from": datetime(2025, 1, 1, tzinfo=timezone.utc),
        "effective_to": None,
        "source": "Test source",
        "methodology": "Test methodology",
    }]
    params = {
        "start": "2026-01-02T00:00:00Z",
        "end": "2026-01-02T23:59:59.999Z",
        "device_id": "device-1",
        "department": "engineering",
    }

    energy = client.get("/api/analytics/energy", headers=headers, params=params)
    assert energy.status_code == 200, energy.text
    assert energy.json()["record_count"] == 1
    assert energy.json()["measured_whole_device_kwh"] == pytest.approx(1.5)
    assert energy.json()["available_departments"] == ["Engineering"]

    devices = client.get("/api/analytics/devices", headers=headers, params=params)
    assert devices.status_code == 200, devices.text
    assert [item["device_id"] for item in devices.json()["devices"]] == ["device-1"]

    carbon = client.get(
        "/api/analytics/carbon",
        headers=headers,
        params={**params, "region": "TEST-REGION"},
    )
    assert carbon.status_code == 200, carbon.text
    assert carbon.json()["measured_kg_co2e"] == pytest.approx(1.0125)
    assert carbon.json()["by_department"] == [{
        "department": "Engineering",
        "measured_kg_co2e": pytest.approx(1.0125),
        "estimated_kg_co2e": 0.0,
    }]


def test_xlsx_detects_and_previews_multiple_sheets(api):
    client, headers = api
    workbook = Workbook()
    first = workbook.active
    first.title = "Workstations"
    first.append(["Hostname", "Date", "CPU Usage"])
    first.append(["ws-01", "2026-01-02", 30])
    second = workbook.create_sheet("Servers")
    second.append(["Device ID", "Timestamp", "Energy kWh", "Measurement Type"])
    second.append(["srv-01", "2026-01-02", 2.5, "measured_whole_device"])
    content = BytesIO()
    workbook.save(content)

    uploaded = client.post(
        "/api/uploads",
        headers=headers,
        files={"file": ("fleet.xlsx", content.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert uploaded.status_code == 201, uploaded.text
    upload_id = uploaded.json()["upload_id"]
    assert uploaded.json()["sheet_names"] == ["Workstations", "Servers"]

    preview = client.post(
        f"/api/uploads/{upload_id}/preview",
        headers=headers,
        json={"sheet_name": "Servers"},
    )
    assert preview.status_code == 200
    assert preview.json()["detected_mapping"]["energy_kwh"] == "Energy kWh"
    assert preview.json()["preview"][0]["Device ID"] == "srv-01"

    validation = client.post(
        f"/api/uploads/{upload_id}/validate",
        headers=headers,
        json={"sheet_name": "Servers"},
    )
    assert validation.status_code == 200
    assert validation.json()["error_count"] == 0


def test_invalid_rows_and_mapping_are_reported_and_partial_import_is_explicit(api):
    client, headers = api
    content = (
        "device_id,timestamp,cpu_utilization_percent\n"
        "D-1,2026-01-02T00:00:00Z,125\n"
        "D-2,2026-01-02T00:00:00Z,45\n"
    ).encode()
    upload_id = _upload_csv(client, headers, content).json()["upload_id"]
    bad_mapping = client.post(
        f"/api/uploads/{upload_id}/validate",
        headers=headers,
        json={"mapping": {"organization_id": "organization_id"}},
    )
    assert bad_mapping.status_code == 422

    validation = client.post(f"/api/uploads/{upload_id}/validate", headers=headers, json={})
    assert validation.status_code == 200
    assert validation.json()["error_count"] == 1
    assert validation.json()["errors"][0]["field"] == "cpu_utilization_percent"
    blocked = client.post(f"/api/uploads/{upload_id}/confirm", headers=headers, json={})
    assert blocked.status_code == 409
    partial = client.post(
        f"/api/uploads/{upload_id}/confirm",
        headers=headers,
        json={"allow_partial": True},
    )
    assert partial.status_code == 200
    assert partial.json()["imported_count"] == 1
    assert partial.json()["invalid_count"] == 1


def test_tenant_isolation_for_upload_records(api):
    client, first_headers = api
    uploaded = _upload_csv(
        client,
        first_headers,
        b"device_id,timestamp,energy_kwh\nD-1,2026-01-02T00:00:00Z,1\n",
    )
    upload_id = uploaded.json()["upload_id"]
    second = client.post(
        "/api/auth/register",
        json={
            "name": "Other Admin",
            "email": "other-org@example.com",
            "organization": "Another Org",
            "password": "secure-password-123",
        },
    )
    second_headers = {"Authorization": f"Bearer {second.json()['access_token']}"}
    assert client.get(f"/api/uploads/{upload_id}", headers=second_headers).status_code == 404
    assert client.get("/api/analytics/energy", headers=second_headers).json()["record_count"] == 0


def test_batch_one_routes_require_authentication(api):
    client, _ = api
    upload_file = {"file": ("sample.csv", b"device_id,timestamp,energy_kwh\nD-1,2026-01-02,1\n", "text/csv")}
    paths = [
        ("get", "/api/uploads"),
        ("get", "/api/uploads/history/list"),
        ("get", "/api/analytics/energy"),
        ("get", "/api/analytics/carbon?region=TEST"),
        ("get", "/api/analytics/devices"),
        ("get", "/api/analytics/applications"),
        ("get", "/api/analytics/trends"),
        ("get", "/api/analytics/emission-factors"),
        ("get", "/api/devices"),
    ]
    for method, path in paths:
        assert client.request(method, path).status_code == 401, path
    assert client.post("/api/uploads", files=upload_file).status_code == 401
    assert client.post(
        "/api/agent/register",
        json={
            "device_id": "unauthenticated-device",
            "hostname": "test",
            "operating_system": "Windows",
            "agent_version": "1.0",
        },
    ).status_code == 401


def test_joules_convert_to_kwh_and_cpu_package_is_excluded_from_carbon():
    frame = pd.DataFrame(
        [
            {"device_id": "cpu-1", "timestamp": "2026-01-01", "cpu package energy joules": 3_600_000},
            {"device_id": "whole-1", "timestamp": "2026-01-01", "energy joules": 3_600_000},
        ]
    )
    mapping = detect_mapping(list(frame.columns))
    result = standardize_dataframe(frame, mapping, "org-a", "file-a", "measured_whole_device")
    cpu_record, whole_record = result["records"]
    assert cpu_record["energy_kwh"] == pytest.approx(1.0)
    assert cpu_record["measurement_type"] == "measured_cpu_package"
    assert whole_record["energy_kwh"] == pytest.approx(1.0)
    assert whole_record["measurement_type"] == "measured_whole_device"

    factors = [{
        "_id": "factor-1",
        "region": "R1",
        "grams_co2e_per_kwh": 675,
        "effective_from": pd.Timestamp("2025-01-01", tz="UTC").to_pydatetime(),
        "effective_to": None,
        "source": "test",
        "methodology": "test",
    }]
    emissions = carbon_summary(result["records"], factors, "R1")
    assert emissions["measured_kg_co2e"] == pytest.approx(0.675)
    assert emissions["excluded_cpu_package_record_count"] == 1
    assert emissions["calculated_record_count"] == 1


def test_carbon_uses_example_factor_and_does_not_calculate_without_one():
    record = {
        "timestamp": "2026-01-01T00:00:00+00:00",
        "energy_kwh": 100,
        "measurement_type": "measured_whole_device",
        "device_id": "D-1",
    }
    no_factor = carbon_summary([record], [], "R1")
    assert no_factor["status"] == "missing_factor"
    assert no_factor["measured_kg_co2e"] == 0

    factor = {
        "region": "R1",
        "grams_co2e_per_kwh": 675,
        "effective_from": pd.Timestamp("2025-01-01", tz="UTC").to_pydatetime(),
        "effective_to": None,
        "source": "Test factor",
        "methodology": "Test methodology",
    }
    result = carbon_summary([record], [factor], "R1")
    assert result["measured_kg_co2e"] == pytest.approx(67.5)
    assert result["total_kg_co2e"] == pytest.approx(67.5)


def test_energy_summary_keeps_cpu_and_unclassified_separate():
    result = energy_summary(
        [
            {"device_id": "D-1", "energy_kwh": 2, "measurement_type": "measured_cpu_package"},
            {"device_id": "D-1", "energy_kwh": 3, "measurement_type": "unclassified"},
            {"device_id": "D-1", "energy_kwh": 4, "measurement_type": "estimated_whole_device"},
        ]
    )
    assert result["whole_device_energy_kwh"] == pytest.approx(4)
    assert result["cpu_package_kwh"] == pytest.approx(2)
    assert result["unclassified_kwh"] == pytest.approx(3)
