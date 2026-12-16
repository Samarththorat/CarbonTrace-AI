from app.services.recommendation_engine import (
    calculate_recommendation_savings,
    generate_recommendations,
)


def test_recommendation_savings_formula_and_missing_data():
    result = calculate_recommendation_savings(
        observed_kwh=150,
        baseline_kwh=100,
        emission_factor_grams_per_kwh=675,
    )
    assert result["estimated_energy_savings_kwh"] == 50
    assert result["estimated_percentage_reduction"] == 50
    assert result["estimated_carbon_savings_kg_co2e"] == 33.75

    unavailable = calculate_recommendation_savings(
        observed_kwh=None,
        baseline_kwh=100,
    )
    assert unavailable["estimated_energy_savings_kwh"] is None
    assert unavailable["estimated_carbon_savings_kg_co2e"] is None
    assert unavailable["estimated_percentage_reduction"] is None

    below_baseline = calculate_recommendation_savings(
        observed_kwh=80,
        baseline_kwh=100,
    )
    assert below_baseline["estimated_energy_savings_kwh"] == 0.0
    assert below_baseline["estimated_percentage_reduction"] == 0.0


def test_recommendations_use_measured_evidence_and_never_invent_savings():
    energy = [
        {
            "measurement_type": "measured_whole_device",
            "application_name": "batch-worker",
            "energy_kwh": 2.0,
        },
        {
            "measurement_type": "measured_whole_device",
            "application_name": "batch-worker",
            "energy_kwh": 1.0,
        },
        {
            "measurement_type": "measured_whole_device",
            "application_name": "reporting",
            "energy_kwh": 0.5,
        },
        {
            "measurement_type": "estimated_whole_device",
            "application_name": "estimated-only",
            "energy_kwh": 1000.0,
        },
        {
            "measurement_type": "measured_cpu_package",
            "application_name": "package-only",
            "energy_kwh": 2000.0,
        },
    ]
    telemetry = [
        {
            "device_id": "idle-device",
            "cpu_utilization_percent": 82,
            "idle_seconds": 600,
        }
        for _ in range(5)
    ]
    investigations = [
        {
            "status": "open",
            "anomaly_category": "device",
            "resource_id": "metered-device",
            "metric": "measured_whole_device_energy_kwh",
            "severity": "high",
            "confidence": "medium",
            "observed_value": 4.0,
            "baseline_value": 1.0,
            "unit": "kWh",
            "investigation_id": "qa-investigation",
            "supporting_evidence": {
                "measurement_type": "measured_whole_device",
            },
        }
    ]

    recommendations = generate_recommendations(energy, telemetry, investigations)
    by_category = {item["category"]: item for item in recommendations}

    assert by_category["application_optimization"]["affected_resource"]["id"] == "batch-worker"
    assert by_category["application_optimization"]["supporting_evidence"]["measurement_type"] == "measured_whole_device"
    assert by_category["energy_efficiency"]["affected_resource"]["id"] == "metered-device"
    assert by_category["operational_improvements"]["supporting_evidence"]["energy_inference"] == "none"
    assert by_category["energy_efficiency"]["estimated_energy_savings_kwh"] == 3.0
    assert by_category["energy_efficiency"]["estimated_percentage_reduction"] == 300.0
    assert by_category["application_optimization"]["estimated_energy_savings_kwh"] is None
    assert by_category["operational_improvements"]["estimated_energy_savings_kwh"] is None
