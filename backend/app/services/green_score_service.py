from datetime import datetime, timezone
from typing import Any

from app.services.analytics import carbon_summary


WEIGHTS = {
    "energy_efficiency": 30,
    "carbon_efficiency": 25,
    "device_utilization": 20,
    "data_completeness": 15,
    "optimization_progress": 10,
}


def _month(record: dict[str, Any]) -> str | None:
    value = record.get("timestamp")
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m")


def _trend_score(
    previous_value: float | None,
    current_value: float | None,
) -> tuple[float | None, str]:
    if previous_value is None or current_value is None or previous_value <= 0:
        return None, "Two comparable positive monthly baselines are required."
    improvement = (previous_value - current_value) / previous_value
    return round(min(100.0, max(0.0, 50 + 50 * improvement)), 2), (
        "Score = clamp(50 + 50 × (previous monthly intensity − current monthly intensity) "
        "/ previous monthly intensity, 0, 100)."
    )


def calculate_green_score(
    energy_records: list[dict[str, Any]],
    telemetry_records: list[dict[str, Any]],
    registered_devices: list[dict[str, Any]],
    recommendations: list[dict[str, Any]],
    factors: list[dict[str, Any]],
    region: str | None,
) -> dict[str, Any]:
    monthly_energy: dict[str, dict[str, Any]] = {}
    complete_records = 0
    for record in energy_records:
        measurement = record.get("measurement_type")
        value = record.get("energy_kwh")
        has_required = (
            record.get("device_id") is not None
            and _month(record) is not None
            and measurement in {
                "measured_whole_device",
                "estimated_whole_device",
                "measured_cpu_package",
                "unclassified",
            }
            and isinstance(value, (int, float))
        )
        complete_records += bool(has_required)
        if measurement != "measured_whole_device" or not isinstance(value, (int, float)):
            continue
        month = _month(record)
        if month is None:
            continue
        bucket = monthly_energy.setdefault(month, {"energy": 0.0, "devices": set(), "records": []})
        bucket["energy"] += float(value)
        bucket["devices"].add(str(record.get("device_id")))
        bucket["records"].append(record)

    ordered_months = sorted(monthly_energy)
    energy_component = None
    if len(ordered_months) >= 2:
        previous, current = (monthly_energy[month] for month in ordered_months[-2:])
        previous_intensity = previous["energy"] / len(previous["devices"]) if previous["devices"] else None
        current_intensity = current["energy"] / len(current["devices"]) if current["devices"] else None
        energy_component, energy_formula = _trend_score(previous_intensity, current_intensity)
        energy_explanation = (
            f"Measured whole-device kWh per reporting-month device; previous={previous_intensity}, "
            f"current={current_intensity}. {energy_formula}"
        )
    else:
        energy_explanation = "At least two monthly periods with measured whole-device energy are required."

    carbon_component = None
    carbon_explanation = (
        "At least two comparable monthly periods and effective regional emission factors are required."
    )
    if region and len(ordered_months) >= 2:
        monthly_carbon: list[float] = []
        for month in ordered_months[-2:]:
            bucket = monthly_energy[month]
            summary = carbon_summary(bucket["records"], factors, region)
            if summary["missing_factor_record_count"] or not summary["calculated_record_count"]:
                monthly_carbon = []
                break
            monthly_carbon.append(
                summary["measured_kg_co2e"] / len(bucket["devices"])
                if bucket["devices"]
                else 0
            )
        if len(monthly_carbon) == 2:
            carbon_component, formula = _trend_score(monthly_carbon[0], monthly_carbon[1])
            carbon_explanation = (
                f"Measured-energy kgCO2e per reporting-month device. {formula}"
            )

    all_samples = len(telemetry_records)
    usable_utilization_samples = sum(
        sample.get("cpu_utilization_percent") is not None
        and sample.get("memory_utilization_percent") is not None
        for sample in telemetry_records
    )
    device_utilization = (
        round(100 * usable_utilization_samples / all_samples, 2)
        if all_samples
        else None
    )
    if device_utilization is not None:
        device_utilization_explanation = (
            f"Percentage of telemetry samples with both CPU and memory utilization; "
            f"{usable_utilization_samples}/{all_samples}. This measures visibility, not device efficiency."
        )
    else:
        device_utilization_explanation = "No device utilization telemetry is available."

    data_completeness = (
        round(100 * complete_records / len(energy_records), 2)
        if energy_records
        else None
    )
    data_explanation = (
        f"Energy records containing device ID, timestamp, supported measurement type, and numeric kWh: "
        f"{complete_records}/{len(energy_records)}."
        if energy_records
        else "No energy records are available."
    )

    actionable = [
        item for item in recommendations
        if item.get("status") != "dismissed"
    ]
    completed = sum(item.get("status") == "completed" for item in actionable)
    optimization_progress = (
        round(100 * completed / len(actionable), 2) if actionable else None
    )

    component_values = {
        "energy_efficiency": energy_component,
        "carbon_efficiency": carbon_component,
        "device_utilization": device_utilization,
        "data_completeness": data_completeness,
        "optimization_progress": optimization_progress,
    }
    explanations = {
        "energy_efficiency": energy_explanation,
        "carbon_efficiency": carbon_explanation,
        "device_utilization": device_utilization_explanation,
        "data_completeness": data_explanation,
        "optimization_progress": (
            f"Completed recommendations / non-dismissed recommendations: {completed}/{len(actionable)}."
            if actionable
            else "No recommendation status data is available."
        ),
    }
    available = [
        (name, value)
        for name, value in component_values.items()
        if value is not None
    ]
    sufficient = energy_component is not None and len(available) >= 2
    total_weight = sum(WEIGHTS[name] for name, _ in available)
    score = (
        round(sum(value * WEIGHTS[name] for name, value in available) / total_weight, 2)
        if sufficient and total_weight
        else None
    )
    components = {
        name: {
            "score": value,
            "weight_percent": WEIGHTS[name],
            "available": value is not None,
            "explanation": explanations[name],
        }
        for name, value in component_values.items()
    }
    return {
        "score": score,
        "status": "available" if sufficient else "insufficient_data",
        "components": components,
        "available_component_count": len(available),
        "formula": (
            "Weighted mean of available components only: energy trend 30%, carbon trend 25%, "
            "utilization telemetry coverage 20%, energy-record completeness 15%, "
            "recommendation completion 10%. Weights are renormalized over available components. "
            "An overall score requires an energy-trend component and at least one other available component."
        ),
        "reporting_region": region,
        "reporting_months": ordered_months[-2:],
        "measurement_scope": (
            "Energy and carbon trends use measured whole-device energy only. Utilization coverage "
            "measures observability and does not imply energy efficiency."
        ),
        "data_limitations": [
            "Unavailable components are omitted and do not reduce the score.",
            "Energy efficiency compares monthly measured whole-device kWh per observed device; it is not normalized for workload or operating hours.",
            "Carbon efficiency requires complete effective emission factors for both reporting months.",
        ],
    }
