from collections import defaultdict
import math
from typing import Any

from app.services.analytics import carbon_summary


WHOLE_DEVICE_TYPES = {"measured_whole_device", "estimated_whole_device"}


def _energy(record: dict[str, Any]) -> float | None:
    if record.get("measurement_type") not in WHOLE_DEVICE_TYPES:
        return None
    value = record.get("energy_kwh")
    try:
        energy = float(value)
    except (TypeError, ValueError):
        return None
    return energy if math.isfinite(energy) and energy >= 0 else None


def simulate_scenario(
    records: list[dict[str, Any]],
    factors: list[dict[str, Any]],
    request: dict[str, Any],
) -> dict[str, Any]:
    eligible = [
        (record, energy)
        for record in records
        if (energy := _energy(record)) is not None
    ]
    measured_baseline = sum(
        energy
        for record, energy in eligible
        if record.get("measurement_type") == "measured_whole_device"
    )
    estimated_baseline = sum(
        energy
        for record, energy in eligible
        if record.get("measurement_type") == "estimated_whole_device"
    )
    baseline = measured_baseline + estimated_baseline
    device_energy: dict[str, float] = defaultdict(float)
    for record, energy in eligible:
        device_id = record.get("device_id")
        if device_id:
            device_energy[str(device_id)] += energy
    device_count = len(device_energy)

    adjusted_baseline = baseline
    if request.get("device_id") is not None:
        target = request["device_id"]
        if target not in device_energy:
            raise ValueError("The selected device has no eligible whole-device energy in this period.")
        adjusted_baseline += request["device_energy_kwh_override"] - device_energy[target]

    active_device_count = request.get("active_device_count")
    active_device_ratio = 1.0
    if active_device_count is not None:
        if device_count == 0:
            raise ValueError("Active-device scaling requires observed device energy records.")
        active_device_ratio = active_device_count / device_count

    baseline_hours = request.get("baseline_operating_hours")
    scenario_hours = request.get("scenario_operating_hours")
    operating_hours_ratio = (
        scenario_hours / baseline_hours if baseline_hours is not None else 1.0
    )
    reduction_ratio = 1 - request.get("energy_reduction_percent", 0) / 100
    scenario_multiplier = active_device_ratio * operating_hours_ratio * reduction_ratio
    simulation_available = bool(eligible)
    simulated_energy = adjusted_baseline * scenario_multiplier if simulation_available else None
    difference = baseline - simulated_energy if simulated_energy is not None else None
    reduction_percent = difference / baseline * 100 if difference is not None and baseline > 0 else None

    carbon = None
    carbon_status = "region_not_selected"
    if request.get("region"):
        carbon = carbon_summary(records, factors, request["region"])
        if request.get("device_id") is not None:
            carbon_status = "not_calculated_device_override_scope_unclassified"
        elif carbon["missing_factor_record_count"] > 0:
            carbon_status = "missing_or_incomplete_factors"
        elif carbon["calculated_record_count"] == 0:
            carbon_status = "no_eligible_carbon_records"
        else:
            carbon_status = "calculated"

    simulated_carbon = None
    carbon_difference = None
    if carbon_status == "calculated" and carbon is not None:
        simulated_carbon = carbon["total_kg_co2e"] * scenario_multiplier
        carbon_difference = carbon["total_kg_co2e"] - simulated_carbon

    assumptions = [
        "Scenario results are simulated estimates, not measured outcomes.",
        "Only measured or estimated whole-device energy is included; CPU-package and unclassified readings are excluded.",
        "Device-count and operating-hour changes assume energy scales linearly with the requested ratios.",
        "The energy-reduction percentage is a user-supplied scenario assumption, not a forecast.",
    ]
    if request.get("device_id") is not None:
        assumptions.append(
            "The supplied device-energy override replaces that device's eligible whole-device energy for this period; its measured/estimated scope is unspecified, so carbon changes are not calculated."
        )
    return {
        "baseline_energy_kwh": round(baseline, 6),
        "adjusted_baseline_energy_kwh": round(adjusted_baseline, 6),
        "baseline_measured_energy_kwh": round(measured_baseline, 6),
        "baseline_estimated_energy_kwh": round(estimated_baseline, 6),
        "simulated_energy_kwh": round(simulated_energy, 6) if simulated_energy is not None else None,
        "energy_difference_kwh": round(difference, 6) if difference is not None else None,
        "percentage_reduction": round(reduction_percent, 4) if reduction_percent is not None else None,
        "baseline_device_count": device_count,
        "scenario_active_device_count": active_device_count,
        "active_device_ratio": round(active_device_ratio, 6),
        "baseline_operating_hours": baseline_hours,
        "scenario_operating_hours": scenario_hours,
        "operating_hours_ratio": round(operating_hours_ratio, 6),
        "energy_reduction_percent": request.get("energy_reduction_percent", 0),
        "estimated_baseline_carbon_kg_co2e": carbon["total_kg_co2e"] if carbon else None,
        "estimated_scenario_carbon_kg_co2e": round(simulated_carbon, 6) if simulated_carbon is not None else None,
        "estimated_carbon_difference_kg_co2e": round(carbon_difference, 6) if carbon_difference is not None else None,
        "carbon_status": carbon_status,
        "carbon_region": request.get("region"),
        "measurement_scope": "Whole-device measured and estimated energy are kept separate in the baseline; package/unclassified energy is excluded.",
        "methodology": (
            "Simulated energy = adjusted baseline × (scenario devices / observed devices, when supplied) "
            "× (scenario hours / baseline hours, when supplied) × (1 − reduction percentage / 100)."
        ),
        "assumptions": assumptions,
        "is_simulated": True,
        "status": "simulated" if simulation_available else "insufficient_data",
    }
