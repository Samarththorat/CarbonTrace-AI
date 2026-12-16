from datetime import datetime, timezone

import pytest

from app.services.analytics import energy_summary
from app.services.green_score_service import calculate_green_score
from app.services.simulation_service import simulate_scenario
from app.services.sustainability_report import build_sustainability_pdf


def _factor() -> dict:
    return {
        "region": "QA-REGION",
        "grams_co2e_per_kwh": 675,
        "source": "QA factor",
        "methodology": "QA-only test factor",
        "effective_from": datetime(2026, 1, 1, tzinfo=timezone.utc),
        "effective_to": None,
    }


def test_simulation_uses_explicit_scaling_and_keeps_energy_scopes_visible():
    records = [
        {
            "device_id": "device-1",
            "timestamp": datetime(2026, 3, 1, tzinfo=timezone.utc),
            "measurement_type": "measured_whole_device",
            "energy_kwh": 10,
        },
        {
            "device_id": "device-1",
            "timestamp": datetime(2026, 3, 1, tzinfo=timezone.utc),
            "measurement_type": "estimated_whole_device",
            "energy_kwh": 4,
        },
        {
            "device_id": "device-2",
            "timestamp": datetime(2026, 3, 1, tzinfo=timezone.utc),
            "measurement_type": "measured_whole_device",
            "energy_kwh": 6,
        },
        {
            "device_id": "device-2",
            "timestamp": datetime(2026, 3, 1, tzinfo=timezone.utc),
            "measurement_type": "measured_cpu_package",
            "energy_kwh": 900,
        },
    ]
    result = simulate_scenario(
        records,
        [_factor()],
        {
            "energy_reduction_percent": 20,
            "active_device_count": 1,
            "baseline_operating_hours": 10,
            "scenario_operating_hours": 5,
            "region": "QA-REGION",
        },
    )
    assert result["baseline_measured_energy_kwh"] == 16
    assert result["baseline_estimated_energy_kwh"] == 4
    assert result["baseline_energy_kwh"] == 20
    assert result["simulated_energy_kwh"] == 4
    assert result["estimated_baseline_carbon_kg_co2e"] == pytest.approx(13.5)
    assert result["estimated_scenario_carbon_kg_co2e"] == pytest.approx(2.7)
    assert "package/unclassified energy is excluded" in result["measurement_scope"]


def test_green_score_explains_available_components_and_pdf_is_valid():
    records = [
        {
            "device_id": "device-1",
            "timestamp": datetime(2026, 3, 1, tzinfo=timezone.utc),
            "energy_kwh": 8,
            "measurement_type": "measured_whole_device",
        },
        {
            "device_id": "device-1",
            "timestamp": datetime(2026, 4, 1, tzinfo=timezone.utc),
            "energy_kwh": 4,
            "measurement_type": "measured_whole_device",
        },
    ]
    score = calculate_green_score(
        records,
        [{"cpu_utilization_percent": 30, "memory_utilization_percent": 55}],
        [{"device_id": "device-1"}],
        [],
        [_factor()],
        "QA-REGION",
    )
    assert score["status"] == "available"
    assert score["score"] is not None
    assert score["components"]["energy_efficiency"]["score"] == 75
    assert score["components"]["carbon_efficiency"]["available"] is True
    assert "Measured whole-device" in score["components"]["energy_efficiency"]["explanation"]
    assert "visibility" in score["components"]["device_utilization"]["explanation"]

    report = {
        "created_at": datetime(2026, 4, 2, tzinfo=timezone.utc),
        "reporting_period": {"start": None, "end": None},
        "region": "QA-REGION",
        "energy": energy_summary(records),
        "carbon": {
            "status": "calculated",
            "measured_kg_co2e": 8.1,
            "estimated_kg_co2e": 0,
            "missing_factor_record_count": 0,
            "factors_used": [_factor()],
        },
        "green_score": score,
    }
    pdf = build_sustainability_pdf(report)
    assert pdf.startswith(b"%PDF")
    assert pdf.endswith(b"%%EOF\n")
