import os
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.config import settings
from app.main import app


def _local_test_mongo():
    parsed = urlparse(settings.mongodb_uri)
    if parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        pytest.skip("MongoDB persistence tests require an explicitly configured local test database.")
    if "test" not in settings.mongodb_db.casefold():
        pytest.skip("MongoDB persistence tests require MONGODB_DB to contain 'test'.")
    return MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500)


def test_registration_survives_a_fresh_backend_process():
    mongo = _local_test_mongo()
    try:
        try:
            mongo.admin.command("ping")
        except PyMongoError as exc:
            pytest.skip(f"MongoDB is not available for persistence integration test: {type(exc).__name__}")

        email = f"persistence-{uuid.uuid4().hex}@example.com"
        password = "restart-check-password-123"
        try:
            with TestClient(app) as client:
                health = client.get("/api/health")
                assert health.status_code == 200
                assert health.json()["persistent"] is True
                registration = client.post(
                    "/api/auth/register",
                    json={
                        "name": "Persistence Verification",
                        "email": email,
                        "organization": "Temporary Verification",
                        "password": password,
                    },
                )
                assert registration.status_code == 201, registration.text

            stored = mongo[settings.mongodb_db].users.find_one({"email": email})
            assert stored is not None
            assert stored["_id"] == registration.json()["user"]["id"]
            assert "password_hash" in stored
            assert "password" not in stored

            probe = """
from fastapi.testclient import TestClient
from app.main import app
import os

with TestClient(app) as client:
    response = client.post("/api/auth/login", json={
        "email": os.environ["CARBONTRACE_PROBE_EMAIL"],
        "password": os.environ["CARBONTRACE_PROBE_PASSWORD"],
    })
    assert response.status_code == 200, response.text
    profile = client.get("/api/auth/me", headers={
        "Authorization": f"Bearer {response.json()['access_token']}",
    })
    assert profile.status_code == 200, profile.text
    assert profile.json()["email"] == os.environ["CARBONTRACE_PROBE_EMAIL"]
"""
            environment = os.environ.copy()
            environment["CARBONTRACE_PROBE_EMAIL"] = email
            environment["CARBONTRACE_PROBE_PASSWORD"] = password
            result = subprocess.run(
                [sys.executable, "-c", probe],
                cwd=Path(__file__).resolve().parents[1],
                env=environment,
                capture_output=True,
                text=True,
                timeout=45,
                check=False,
            )
            assert result.returncode == 0, result.stdout + result.stderr
        finally:
            mongo[settings.mongodb_db].users.delete_one({"email": email})
    finally:
        mongo.close()


def test_batch_one_import_and_telemetry_are_persisted_in_mongodb():
    mongo = _local_test_mongo()
    email = f"batch-one-{uuid.uuid4().hex}@example.com"
    try:
        try:
            mongo.admin.command("ping")
        except PyMongoError as exc:
            pytest.skip(f"MongoDB is not available for Batch 1 persistence test: {type(exc).__name__}")

        probe = r"""
import os
from fastapi.testclient import TestClient
from pymongo import MongoClient
from app.config import settings
from app.main import app

mongo = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500)
database = mongo[settings.mongodb_db]
email = os.environ["CARBONTRACE_BATCH1_EMAIL"]
organization_id = None
try:
    with TestClient(app) as client:
        registration = client.post("/api/auth/register", json={
            "name": "Batch 1 Persistence",
            "email": email,
            "organization": "Temporary Batch 1 Verification",
            "password": "temporary-batch-one-password-123",
        })
        assert registration.status_code == 201, registration.text
        token = registration.json()["access_token"]
        user = database.users.find_one({"email": email})
        assert user is not None
        organization_id = user["organization_id"]
        headers = {"Authorization": f"Bearer {token}"}

        upload = client.post("/api/uploads", headers=headers, files={"file": (
            "temporary-batch-one.csv",
            b"device_id,timestamp,energy_kwh,application_name\n"
            b"mongo-device-001,2026-02-01T10:00:00Z,1.25,Build\n",
            "text/csv",
        )})
        assert upload.status_code == 201, upload.text
        upload_id = upload.json()["upload_id"]
        validated = client.post(f"/api/uploads/{upload_id}/validate", headers=headers, json={
            "measurement_type_default": "measured_whole_device",
        })
        assert validated.status_code == 200, validated.text
        confirmed = client.post(f"/api/uploads/{upload_id}/confirm", headers=headers, json={})
        assert confirmed.status_code == 200, confirmed.text

        device = client.post("/api/agent/register", headers=headers, json={
            "device_id": "mongo-agent-device-001",
            "hostname": "MONGO-TEST-DEVICE",
            "operating_system": "Windows 11",
            "agent_version": "1.0.0",
        })
        assert device.status_code == 201, device.text
        telemetry = client.post("/api/agent/telemetry", headers={
            "X-Agent-Token": device.json()["agent_token"],
        }, json={
            "device_id": "mongo-agent-device-001",
            "timestamp": "2026-02-01T10:00:00Z",
            "cpu_utilization_percent": 23,
            "memory_utilization_percent": 51,
            "uptime_seconds": 3600,
            "power_source": "ac",
            "measurement_type": "unavailable",
            "processes": [{"name": "agent-test.exe", "cpu_percent": 1, "memory_percent": 2}],
        })
        assert telemetry.status_code == 201, telemetry.text
        history = client.get("/api/uploads/history/list", headers=headers)
        assert history.status_code == 200, history.text
        assert len(history.json()["imports"]) == 1
        device_list = client.get("/api/devices", headers=headers)
        assert device_list.status_code == 200, device_list.text
        assert len(device_list.json()["devices"]) == 1
        device_detail = client.get("/api/devices/mongo-agent-device-001", headers=headers)
        assert device_detail.status_code == 200, device_detail.text
        telemetry_history = client.get(
            "/api/devices/mongo-agent-device-001/telemetry",
            headers=headers,
        )
        assert telemetry_history.status_code == 200, telemetry_history.text
        assert len(telemetry_history.json()["telemetry"]) == 1

    stored_upload = database.uploaded_files.find_one({
        "_id": upload_id, "organization_id": organization_id,
    })
    assert stored_upload is not None
    assert stored_upload["content"].startswith(b"device_id,timestamp")
    assert database.import_history.find_one({
        "upload_id": upload_id, "organization_id": organization_id,
    }) is not None
    energy = database.energy_records.find_one({
        "device_id": "mongo-device-001", "organization_id": organization_id,
    })
    assert energy is not None and energy["energy_kwh"] == 1.25
    assert database.application_records.find_one({
        "application_name": "Build", "organization_id": organization_id,
    }) is not None
    assert database.devices.find_one({
        "device_id": "mongo-agent-device-001", "organization_id": organization_id,
    }) is not None
    assert database.device_telemetry.find_one({
        "device_id": "mongo-agent-device-001", "organization_id": organization_id,
    }) is not None
finally:
    if organization_id:
        for collection_name in (
            "uploaded_files", "import_history", "energy_records", "devices",
            "device_telemetry", "application_records", "carbon_records",
            "emission_factors",
        ):
            database[collection_name].delete_many({"organization_id": organization_id})
    database.users.delete_one({"email": email})
    mongo.close()
"""
        environment = os.environ.copy()
        environment["CARBONTRACE_BATCH1_EMAIL"] = email
        result = subprocess.run(
            [sys.executable, "-c", probe],
            cwd=Path(__file__).resolve().parents[1],
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
    finally:
        mongo.close()


def test_batch_two_assistant_optimization_and_reports_are_persisted_in_mongodb():
    mongo = _local_test_mongo()
    email = f"batch-two-{uuid.uuid4().hex}@example.com"
    try:
        try:
            mongo.admin.command("ping")
        except PyMongoError as exc:
            pytest.skip(f"MongoDB is not available for Batch 2 persistence test: {type(exc).__name__}")
        probe = r"""
import os
import uuid
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from pymongo import MongoClient
from app.config import settings
from app.main import app

mongo = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500)
database = mongo[settings.mongodb_db]
email = os.environ["CARBONTRACE_BATCH2_EMAIL"]
organization_id = None
try:
    with TestClient(app) as client:
        registration = client.post("/api/auth/register", json={
            "name": "Batch 2 Persistence",
            "email": email,
            "organization": f"Temporary Batch 2 {uuid.uuid4().hex}",
            "password": "temporary-batch-two-password-123",
        })
        assert registration.status_code == 201, registration.text
        token = registration.json()["access_token"]
        user = database.users.find_one({"email": email})
        assert user is not None
        organization_id = user["organization_id"]
        headers = {"Authorization": f"Bearer {token}"}
        database.energy_records.insert_one({
            "organization_id": organization_id,
            "record_id": f"batch-two-{uuid.uuid4().hex}",
            "device_id": "batch-two-persistence-device",
            "device_name": "Persistence Test Device",
            "timestamp": datetime(2026, 3, 10, tzinfo=timezone.utc),
            "energy_kwh": 2.5,
            "measurement_type": "measured_whole_device",
        })

        chat = client.post("/api/assistant/chat", headers=headers, json={
            "message": "What is our total energy consumption?",
        })
        assert chat.status_code == 200, chat.text
        simulation = client.post("/api/simulations", headers=headers, json={
            "energy_reduction_percent": 10,
        })
        assert simulation.status_code == 200, simulation.text
        score = client.post("/api/green-score/snapshots", headers=headers)
        assert score.status_code == 200, score.text
        report = client.post("/api/reports", headers=headers, json={})
        assert report.status_code == 200, report.text

        conversation_id = chat.json()["conversation_id"]
        simulation_id = simulation.json()["simulation_id"]
        report_id = report.json()["report_id"]
        assert database.chat_conversations.find_one({
            "organization_id": organization_id,
            "user_id": registration.json()["user"]["id"],
            "conversation_id": conversation_id,
        }) is not None
        assert database.simulations.find_one({
            "organization_id": organization_id,
            "simulation_id": simulation_id,
        }) is not None
        assert database.green_score_history.find_one({
            "organization_id": organization_id,
        }) is not None
        stored_report = database.sustainability_reports.find_one({
            "organization_id": organization_id,
            "report_id": report_id,
        })
        assert stored_report is not None
        assert stored_report["energy"]["measured_whole_device_kwh"] == 2.5

        pdf = client.get(f"/api/reports/{report_id}/download", headers=headers)
        assert pdf.status_code == 200
        assert pdf.content.startswith(b"%PDF")
finally:
    if organization_id:
        for collection_name in (
            "energy_records", "chat_conversations", "simulations",
            "green_score_history", "sustainability_reports",
        ):
            database[collection_name].delete_many({"organization_id": organization_id})
    database.users.delete_one({"email": email})
    mongo.close()
"""
        environment = os.environ.copy()
        environment["CARBONTRACE_BATCH2_EMAIL"] = email
        result = subprocess.run(
            [sys.executable, "-c", probe],
            cwd=Path(__file__).resolve().parents[1],
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
    finally:
        try:
            mongo[settings.mongodb_db].users.delete_one({"email": email})
        except PyMongoError:
            pass
        mongo.close()
