from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import users as user_store
from app.database.memory import memory_db
from app.main import app
from app.services.chatbot_service import answer_from_organization_data
from app.services.gemini_service import (
    GeminiServiceError,
    generate_grounded_answer,
)
from app.services.simulation_service import simulate_scenario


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
                "name": "Optimization Owner",
                "email": "optimization-owner@example.com",
                "organization": "Optimization Org",
                "password": "secure-password-123",
            },
        )
        assert registration.status_code == 201
        token = registration.json()["access_token"]
        owner = next(
            item for item in memory_db._collections["users"]
            if item["email"] == "optimization-owner@example.com"
        )
        yield client, {"Authorization": f"Bearer {token}"}, owner


def _energy_record(
    organization_id: str,
    *,
    record_id: str,
    value: float,
    measurement: str,
    timestamp: datetime | None = None,
) -> dict:
    return {
        "organization_id": organization_id,
        "record_id": record_id,
        "device_id": "device-01",
        "device_name": "Office Workstation",
        "timestamp": timestamp or datetime(2026, 3, 10, tzinfo=timezone.utc),
        "energy_kwh": value,
        "measurement_type": measurement,
    }


def test_simulation_labels_scopes_and_excludes_invalid_energy_values():
    records = [
        {
            "measurement_type": "measured_whole_device",
            "energy_kwh": 10,
            "device_id": "device-01",
        },
        {
            "measurement_type": "estimated_whole_device",
            "energy_kwh": 5,
            "device_id": "device-01",
        },
        {
            "measurement_type": "measured_cpu_package",
            "energy_kwh": 30,
            "device_id": "device-01",
        },
        {
            "measurement_type": "unclassified",
            "energy_kwh": 20,
            "device_id": "device-01",
        },
        {
            "measurement_type": "measured_whole_device",
            "energy_kwh": float("inf"),
            "device_id": "device-01",
        },
    ]
    result = simulate_scenario(
        records,
        [],
        {"energy_reduction_percent": 10},
    )
    assert result["baseline_measured_energy_kwh"] == 10
    assert result["baseline_estimated_energy_kwh"] == 5
    assert result["baseline_energy_kwh"] == 15
    assert result["simulated_energy_kwh"] == 13.5
    assert result["estimated_baseline_carbon_kg_co2e"] is None


def test_simulation_reports_insufficient_data_instead_of_zero_as_a_measurement():
    result = simulate_scenario([], [], {"energy_reduction_percent": 20})
    assert result["status"] == "insufficient_data"
    assert result["simulated_energy_kwh"] is None
    assert result["energy_difference_kwh"] is None


def test_assistant_uses_scoped_facts_persists_history_and_requires_auth(api):
    client, headers, owner = api
    memory_db._collections.setdefault("energy_records", []).append(
        _energy_record(
            owner["organization_id"],
            record_id="owned-energy-1",
            value=12,
            measurement="measured_whole_device",
        )
    )
    assert client.post("/api/assistant/chat", json={"message": "How much energy?"}).status_code == 401

    response = client.post(
        "/api/assistant/chat",
        headers=headers,
        json={"message": "What is our total energy consumption?"},
    )
    assert response.status_code == 200, response.text
    assert "12" in response.json()["answer"]
    assert "measured as whole-device" in response.json()["answer"]
    conversation_id = response.json()["conversation_id"]
    history = client.get("/api/assistant/conversations", headers=headers)
    assert history.status_code == 200
    assert history.json()["conversations"][0]["message_count"] == 2
    detail = client.get(
        f"/api/assistant/conversations/{conversation_id}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["messages"][1]["provider"] == "organization_data"

    second = client.post(
        "/api/auth/register",
        json={
            "name": "Other Owner",
            "email": "optimization-other@example.com",
            "organization": "Other Org",
            "password": "secure-password-123",
        },
    )
    other_headers = {"Authorization": f"Bearer {second.json()['access_token']}"}
    assert client.get(
        f"/api/assistant/conversations/{conversation_id}",
        headers=other_headers,
    ).status_code == 404
    assert client.get("/api/assistant/conversations", headers=other_headers).json()["conversations"] == []


def test_assistant_quick_questions_return_grounded_energy_and_recommendation_answers():
    context = {
        "sources": ["/api/analytics/energy", "/api/recommendations"],
        "energy": {
            "daily": [
                {"measured_whole_device_kwh": 10},
                {"measured_whole_device_kwh": 14},
            ],
        },
        "active_recommendations": [
            {"priority": "medium", "title": "Review application energy attribution"},
            {"priority": "high", "title": "Investigate unusual whole-device energy readings"},
        ],
    }

    increase = answer_from_organization_data(
        "Why did our energy consumption increase?",
        context,
    )
    assert "changed by 4 kWh" in increase["answer"]
    assert "do not establish why" in increase["answer"]
    assert increase["sources"] == context["sources"]

    reduce_carbon = answer_from_organization_data(
        "What can we do to reduce carbon emissions?",
        context,
    )
    assert "Current evidence-based actions to review" in reduce_carbon["answer"]
    assert "savings remain unquantified" in reduce_carbon["answer"]

    prioritize = answer_from_organization_data(
        "Which recommendations should we prioritize?",
        context,
    )
    assert "highest current priority is high" in prioritize["answer"]


def test_gemini_sharing_is_opt_in_and_only_aggregate_context_is_sent():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "Private device name" not in request.content.decode()
        assert request.headers["x-goog-api-key"] == "test-key"
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "Grounded answer."}]}}]},
        )

    with pytest.raises(GeminiServiceError, match="data sharing is disabled"):
        import asyncio

        asyncio.run(
            generate_grounded_answer(
                "Question",
                {"record_count": 1},
                [],
                api_key="test-key",
                model="gemini-test",
                data_sharing_enabled=False,
            )
        )

    answer = __import__("asyncio").run(
        generate_grounded_answer(
            "Question",
            {"record_count": 1},
            [],
            api_key="test-key",
            model="gemini-test",
            data_sharing_enabled=True,
            transport=httpx.MockTransport(handler),
        )
    )
    assert answer == "Grounded answer."


def test_gemini_missing_key_timeout_and_history_contract():
    async def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("provider timeout")

    with pytest.raises(GeminiServiceError, match="not configured"):
        __import__("asyncio").run(
            generate_grounded_answer(
                "Question",
                {"record_count": 1},
                [],
                api_key="",
                model="gemini-test",
                data_sharing_enabled=True,
            )
        )

    with pytest.raises(GeminiServiceError, match="timed out"):
        __import__("asyncio").run(
            generate_grounded_answer(
                "Question",
                {"record_count": 1},
                [{"role": "user", "content": "previous question"}],
                api_key="test-key",
                model="gemini-test",
                data_sharing_enabled=True,
                transport=httpx.MockTransport(timeout_handler),
            )
        )


def test_gemini_provider_status_never_exposes_key():
    from app.services.gemini_service import provider_status

    status = provider_status("secret-key", True, "gemini-test")
    assert "secret-key" not in repr(status)
    assert status["configured"] is True
    assert status["status"] == "configured"

    disabled = provider_status("", False, "gemini-test")
    assert disabled["configured"] is False
    assert disabled["sharing_enabled"] is False


def test_assistant_gemini_failure_returns_explicit_error_and_does_not_save_history(api, monkeypatch):
    from app.api import assistant as assistant_api

    client, headers, _ = api
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "gemini_data_sharing_enabled", True)
    response = client.post(
        "/api/assistant/chat",
        headers=headers,
        json={"message": "Explain a general sustainability concept."},
    )
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]
    assert client.get("/api/assistant/conversations", headers=headers).json()["conversations"] == []
    assert assistant_api.router


def test_simulation_score_snapshot_and_report_routes_are_scoped(api):
    client, headers, owner = api
    records = [
        _energy_record(
            owner["organization_id"],
            record_id="measured-1",
            value=3.5,
            measurement="measured_whole_device",
        ),
        _energy_record(
            owner["organization_id"],
            record_id="estimated-1",
            value=1.5,
            measurement="estimated_whole_device",
        ),
        _energy_record(
            owner["organization_id"],
            record_id="cpu-1",
            value=8,
            measurement="measured_cpu_package",
        ),
    ]
    memory_db._collections["energy_records"] = records

    simulation = client.post(
        "/api/simulations",
        headers=headers,
        json={"energy_reduction_percent": 20},
    )
    assert simulation.status_code == 200, simulation.text
    assert simulation.json()["baseline_energy_kwh"] == 5
    assert simulation.json()["simulated_energy_kwh"] == 4
    assert simulation.json()["is_simulated"] is True
    assert client.get("/api/simulations", headers=headers).json()["simulations"]

    score = client.get("/api/green-score", headers=headers)
    assert score.status_code == 200
    assert score.json()["status"] == "insufficient_data"
    snapshot = client.post("/api/green-score/snapshots", headers=headers)
    assert snapshot.status_code == 200
    assert len(client.get("/api/green-score/history", headers=headers).json()["snapshots"]) == 1

    created = client.post("/api/reports", headers=headers, json={})
    assert created.status_code == 200, created.text
    report_id = created.json()["report_id"]
    pdf = client.get(f"/api/reports/{report_id}/download", headers=headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert client.get("/api/reports", headers=headers).json()["reports"][0]["report_id"] == report_id

    other = client.post(
        "/api/auth/register",
        json={
            "name": "Report Viewer",
            "email": "report-other@example.com",
            "organization": "Separate Org",
            "password": "secure-password-123",
        },
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(f"/api/reports/{report_id}/download", headers=other_headers).status_code == 404
    assert client.get("/api/simulations", headers=other_headers).json()["simulations"] == []


def test_batch_two_routes_require_authentication(api):
    client, _, _ = api
    assert client.post("/api/assistant/chat", json={"message": "Energy?"}).status_code == 401
    assert client.get("/api/assistant/conversations").status_code == 401
    assert client.get("/api/green-score").status_code == 401
    assert client.get("/api/green-score/history").status_code == 401
    assert client.post("/api/simulations", json={}).status_code == 401
    assert client.get("/api/simulations").status_code == 401
    assert client.post("/api/reports", json={}).status_code == 401
    assert client.get("/api/reports").status_code == 401
