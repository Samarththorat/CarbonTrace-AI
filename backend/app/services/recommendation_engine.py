from collections import defaultdict
import hashlib
import math
from typing import Any


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _key(rule: str, resource_type: str, resource_id: str) -> str:
    return hashlib.sha256(
        f"{rule}|{resource_type}|{resource_id}".encode("utf-8")
    ).hexdigest()


def calculate_recommendation_savings(
    *,
    observed_kwh: Any,
    baseline_kwh: Any,
    emission_factor_grams_per_kwh: Any = None,
) -> dict[str, Any]:
    """
    Calculate a potential saving only when a measured value and positive
    baseline are both available. The difference is an upper-bound potential,
    not a guaranteed reduction or an actual before/after result.
    """
    observed = _finite(observed_kwh)
    baseline = _finite(baseline_kwh)
    if observed is None or baseline is None or baseline <= 0:
        return {
            "estimated_energy_savings_kwh": None,
            "estimated_carbon_savings_kg_co2e": None,
            "estimated_percentage_reduction": None,
            "calculation_methodology": (
                "Savings unavailable: a positive measured baseline and observed "
                "whole-device value are required."
            ),
        }
    if observed <= baseline:
        return {
            "estimated_energy_savings_kwh": 0.0,
            "estimated_carbon_savings_kg_co2e": None,
            "estimated_percentage_reduction": 0.0,
            "calculation_methodology": (
                "The observed measured whole-device value is not above the robust "
                "baseline, so no positive excess-energy saving is estimated."
            ),
        }

    excess_kwh = observed - baseline
    percentage = excess_kwh / baseline * 100
    carbon = None
    factor = _finite(emission_factor_grams_per_kwh)
    methodology = (
        "Potential energy saving is max(observed measured whole-device kWh "
        "- robust baseline kWh, 0). This is an upper-bound potential for one "
        "observation, not a measured savings result."
    )
    if factor is not None and factor >= 0:
        carbon = excess_kwh * factor / 1000
        methodology += (
            f" Carbon potential uses the supplied factor of {factor:g} gCO2e/kWh "
            "and is kgCO2e = kWh × gCO2e/kWh ÷ 1000."
        )
    else:
        methodology += " Carbon savings are unavailable until a valid emission factor is supplied."
    return {
        "estimated_energy_savings_kwh": round(excess_kwh, 6),
        "estimated_carbon_savings_kg_co2e": round(carbon, 6) if carbon is not None else None,
        "estimated_percentage_reduction": round(percentage, 6),
        "calculation_methodology": methodology,
    }


def _recommendation(
    *,
    rule: str,
    title: str,
    description: str,
    category: str,
    resource_type: str,
    resource_id: str,
    evidence: dict[str, Any],
    priority: str,
    difficulty: str,
    confidence: str,
    actions: list[str],
    estimated_energy_savings_kwh: float | None = None,
    estimated_carbon_savings_kg_co2e: float | None = None,
    estimated_percentage_reduction: float | None = None,
    calculation_methodology: str | None = None,
) -> dict[str, Any]:
    return {
        "recommendation_key": _key(rule, resource_type, resource_id),
        "title": title,
        "description": description,
        "category": category,
        "affected_resource": {
            "type": resource_type,
            "id": resource_id,
        },
        "supporting_evidence": evidence,
        "priority": priority,
        "estimated_energy_savings_kwh": estimated_energy_savings_kwh,
        "estimated_carbon_savings_kg_co2e": estimated_carbon_savings_kg_co2e,
        "estimated_percentage_reduction": estimated_percentage_reduction,
        "calculation_methodology": calculation_methodology or (
            "Savings are not quantified: no validated action-specific reduction "
            "factor or before/after measurement is available."
        ),
        "implementation_difficulty": difficulty,
        "expected_impact": "qualitative",
        "confidence": confidence,
        "recommended_actions": actions,
        "status": "open",
        "notes": [],
    }


def generate_recommendations(
    energy_records: list[dict[str, Any]],
    telemetry_records: list[dict[str, Any]],
    investigations: list[dict[str, Any]],
    emission_factor_grams_per_kwh: Any = None,
) -> list[dict[str, Any]]:
    recommendations: list[dict[str, Any]] = []
    seen: set[str] = set()

    for finding in investigations:
        if finding.get("status") != "open":
            continue
        evidence = finding.get("supporting_evidence") or {}
        measurement_type = evidence.get("measurement_type")
        if (
            finding.get("anomaly_category") != "device"
            or measurement_type not in {"measured_whole_device", "estimated_whole_device"}
        ):
            continue
        resource_id = str(finding.get("resource_id") or "")
        if not resource_id:
            continue
        rule = f"energy-anomaly:{finding.get('metric')}:{measurement_type}"
        savings = calculate_recommendation_savings(
            observed_kwh=finding.get("observed_value"),
            baseline_kwh=finding.get("baseline_value"),
            emission_factor_grams_per_kwh=(
                emission_factor_grams_per_kwh
                if measurement_type == "measured_whole_device"
                else None
            ),
        )
        recommendation = _recommendation(
            rule=rule,
            title="Investigate unusual whole-device energy readings",
            description=(
                "A device energy series is statistically unusual. This is an investigation "
                "lead, not evidence that the device wastes energy."
            ),
            category="energy_efficiency",
            resource_type="device",
            resource_id=resource_id,
            evidence={
                "investigation_id": finding.get("investigation_id"),
                "observed_value": finding.get("observed_value"),
                "baseline_value": finding.get("baseline_value"),
                "unit": finding.get("unit"),
                "measurement_type": measurement_type,
            },
            priority="high" if finding.get("severity") in {"critical", "high"} else "medium",
            difficulty="low",
            confidence=finding.get("confidence", "low"),
            estimated_energy_savings_kwh=(
                savings["estimated_energy_savings_kwh"]
                if measurement_type == "measured_whole_device"
                else None
            ),
            estimated_carbon_savings_kg_co2e=(
                savings["estimated_carbon_savings_kg_co2e"]
                if measurement_type == "measured_whole_device"
                else None
            ),
            estimated_percentage_reduction=(
                savings["estimated_percentage_reduction"]
                if measurement_type == "measured_whole_device"
                else None
            ),
            calculation_methodology=(
                savings["calculation_methodology"]
                if measurement_type == "measured_whole_device"
                else "Savings unavailable for estimated whole-device data; only measured "
                "whole-device observations support this potential calculation."
            ),
            actions=[
                "Verify the meter, interval, and measurement scope.",
                "Compare the affected interval with workload and operating schedules.",
                "Record a measured before/after baseline before estimating savings.",
            ],
        )
        if recommendation["recommendation_key"] not in seen:
            seen.add(recommendation["recommendation_key"])
            recommendations.append(recommendation)

    measured_by_application: dict[str, float] = defaultdict(float)
    application_record_count: dict[str, int] = defaultdict(int)
    for record in energy_records:
        if record.get("measurement_type") != "measured_whole_device":
            continue
        application = record.get("application_name")
        energy = _finite(record.get("energy_kwh"))
        if application and energy is not None and energy >= 0:
            measured_by_application[str(application)] += energy
            application_record_count[str(application)] += 1
    ranked_applications = sorted(
        measured_by_application.items(),
        key=lambda item: item[1],
        reverse=True,
    )
    if len(ranked_applications) >= 2 and ranked_applications[0][1] > 0:
        application, energy = ranked_applications[0]
        recommendations.append(
            _recommendation(
                rule="measured-application-attribution-review",
                title="Review application energy attribution",
                description=(
                    "This application has the highest attributed measured whole-device "
                    "energy in the available records. Ranking alone does not imply inefficiency."
                ),
                category="application_optimization",
                resource_type="application",
                resource_id=application,
                evidence={
                    "measured_whole_device_energy_kwh": round(energy, 6),
                    "record_count": application_record_count[application],
                    "measurement_type": "measured_whole_device",
                    "compared_application_count": len(ranked_applications),
                },
                priority="medium",
                difficulty="medium",
                confidence="medium",
                actions=[
                    "Confirm the application mapping and energy attribution method.",
                    "Review workload purpose, scheduling, and service-level requirements.",
                    "Only claim savings after a controlled measured comparison.",
                ],
            )
        )

    utilization_by_device: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sample in telemetry_records:
        device_id = str(sample.get("device_id") or "")
        cpu = _finite(sample.get("cpu_utilization_percent"))
        idle = _finite(sample.get("idle_seconds"))
        if device_id and cpu is not None and idle is not None:
            utilization_by_device[device_id].append(
                {"cpu_percent": cpu, "idle_seconds": idle}
            )
    for device_id, samples in utilization_by_device.items():
        if len(samples) < 5:
            continue
        cpu_values = sorted(sample["cpu_percent"] for sample in samples)
        idle_values = sorted(sample["idle_seconds"] for sample in samples)
        middle = len(samples) // 2
        median_cpu = cpu_values[middle]
        median_idle = idle_values[middle]
        if median_cpu < 70 or median_idle < 300:
            continue
        recommendation = _recommendation(
            rule="high-cpu-during-user-idle-review",
            title="Review sustained workload during user-idle periods",
            description=(
                "Repeated telemetry shows elevated CPU utilization while the device reports "
                "a long user-idle interval. CPU utilization is not an energy measurement."
            ),
            category="operational_improvements",
            resource_type="device",
            resource_id=device_id,
            evidence={
                "median_cpu_utilization_percent": median_cpu,
                "median_user_idle_seconds": median_idle,
                "sample_count": len(samples),
                "energy_inference": "none",
            },
            priority="medium",
            difficulty="low",
            confidence="medium",
            actions=[
                "Review authorized process names and scheduled background tasks.",
                "Check whether the workload is expected during idle periods.",
                "Use a power meter or eligible energy source to assess any energy impact.",
            ],
        )
        if recommendation["recommendation_key"] not in seen:
            seen.add(recommendation["recommendation_key"])
            recommendations.append(recommendation)

    return recommendations
