from collections import defaultdict
from datetime import datetime, timezone
from typing import Any


WHOLE_DEVICE_TYPES = {"measured_whole_device", "estimated_whole_device"}


def _energy_kwh(record: dict[str, Any]) -> float | None:
    value = record.get("energy_kwh")
    if value is not None:
        return float(value)
    joules = record.get("cpu_energy_joules")
    return float(joules) / 3_600_000 if joules is not None else None


def _timestamp(record: dict[str, Any]) -> datetime | None:
    value = record.get("timestamp")
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def energy_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    totals = {
        "measured_whole_device_kwh": 0.0,
        "estimated_whole_device_kwh": 0.0,
        "cpu_package_kwh": 0.0,
        "unclassified_kwh": 0.0,
    }
    devices: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"device_id": None, "device_name": None, **{key: 0.0 for key in totals}}
    )
    applications: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"application_name": None, **{key: 0.0 for key in totals}}
    )
    daily: dict[str, dict[str, float]] = defaultdict(lambda: {key: 0.0 for key in totals})
    monthly: dict[str, dict[str, float]] = defaultdict(lambda: {key: 0.0 for key in totals})
    utilization: dict[str, dict[str, float]] = defaultdict(
        lambda: {
            "cpu_total": 0.0,
            "cpu_count": 0,
            "memory_total": 0.0,
            "memory_count": 0,
            "gpu_total": 0.0,
            "gpu_count": 0,
            "idle_seconds": 0.0,
        }
    )

    for record in records:
        scope = record.get("measurement_type", "unclassified")
        kwh = _energy_kwh(record)
        if kwh is not None and kwh >= 0:
            if scope == "measured_cpu_package":
                category = "cpu_package_kwh"
            elif scope == "measured_whole_device":
                category = "measured_whole_device_kwh"
            elif scope == "estimated_whole_device":
                category = "estimated_whole_device_kwh"
            else:
                category = "unclassified_kwh"
            totals[category] += kwh

            device_key = record.get("device_id") or record.get("device_name") or "Unknown device"
            device = devices[device_key]
            device["device_id"] = record.get("device_id")
            device["device_name"] = record.get("device_name") or device_key
            device[category] += kwh

            app_name = record.get("application_name")
            if app_name:
                application = applications[app_name]
                application["application_name"] = app_name
                application[category] += kwh

            timestamp = _timestamp(record)
            if timestamp:
                daily[timestamp.date().isoformat()][category] += kwh
                monthly[timestamp.strftime("%Y-%m")][category] += kwh

        device_key = record.get("device_id") or record.get("device_name")
        if device_key:
            summary = utilization[device_key]
            if record.get("cpu_utilization_percent") is not None:
                summary["cpu_total"] += float(record["cpu_utilization_percent"])
                summary["cpu_count"] += 1
            if record.get("memory_utilization_percent") is not None:
                summary["memory_total"] += float(record["memory_utilization_percent"])
                summary["memory_count"] += 1
            if record.get("gpu_utilization_percent") is not None:
                summary["gpu_total"] += float(record["gpu_utilization_percent"])
                summary["gpu_count"] += 1
            if record.get("idle_seconds") is not None:
                summary["idle_seconds"] += float(record["idle_seconds"])

    device_rows = []
    for values in devices.values():
        device_rows.append(
            {
                **values,
                "energy_kwh": values["measured_whole_device_kwh"] + values["estimated_whole_device_kwh"],
                "scope_note": "Measured and estimated whole-device energy are shown separately.",
            }
        )
    application_rows = [
        {
            **values,
            "attributed_energy_kwh": values["measured_whole_device_kwh"] + values["estimated_whole_device_kwh"],
            "scope_note": "CPU-package and unclassified energy are excluded from attributed totals.",
        }
        for values in applications.values()
    ]

    return {
        **totals,
        "whole_device_energy_kwh": totals["measured_whole_device_kwh"] + totals["estimated_whole_device_kwh"],
        "devices": sorted(device_rows, key=lambda row: row["energy_kwh"], reverse=True),
        "applications": sorted(application_rows, key=lambda row: row["attributed_energy_kwh"], reverse=True),
        "daily": [{"date": key, **values} for key, values in sorted(daily.items())],
        "monthly": [{"month": key, **values} for key, values in sorted(monthly.items())],
        "utilization_by_device": [
            {
                "device_id": key,
                "average_cpu_percent": round(value["cpu_total"] / value["cpu_count"], 2) if value["cpu_count"] else None,
                "average_memory_percent": round(value["memory_total"] / value["memory_count"], 2) if value["memory_count"] else None,
                "average_gpu_percent": round(value["gpu_total"] / value["gpu_count"], 2) if value["gpu_count"] else None,
                "idle_seconds": value["idle_seconds"],
            }
            for key, value in sorted(utilization.items())
        ],
        "record_count": len(records),
        "energy_scope": "Whole-device totals exclude CPU-package and unclassified measurements.",
    }


def device_summaries(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    energy = energy_summary(records)
    energy_by_id = {row["device_id"] or row["device_name"]: row for row in energy["devices"]}
    utilization_by_id = {row["device_id"]: row for row in energy["utilization_by_device"]}
    keys = set(energy_by_id) | set(utilization_by_id)
    return [
        {
            "device_id": key,
            "device_name": (energy_by_id.get(key) or {}).get("device_name") or key,
            "energy_kwh": (energy_by_id.get(key) or {}).get("energy_kwh", 0.0),
            "measured_whole_device_kwh": (energy_by_id.get(key) or {}).get("measured_whole_device_kwh", 0.0),
            "estimated_whole_device_kwh": (energy_by_id.get(key) or {}).get("estimated_whole_device_kwh", 0.0),
            "cpu_package_kwh": (energy_by_id.get(key) or {}).get("cpu_package_kwh", 0.0),
            "average_cpu_percent": (utilization_by_id.get(key) or {}).get("average_cpu_percent"),
            "average_memory_percent": (utilization_by_id.get(key) or {}).get("average_memory_percent"),
            "average_gpu_percent": (utilization_by_id.get(key) or {}).get("average_gpu_percent"),
            "idle_seconds": (utilization_by_id.get(key) or {}).get("idle_seconds", 0.0),
        }
        for key in sorted(keys)
    ]


def carbon_summary(
    records: list[dict[str, Any]],
    factors: list[dict[str, Any]],
    region: str,
) -> dict[str, Any]:
    active_factors = sorted(
        (factor for factor in factors if factor.get("region", "").casefold() == region.casefold()),
        key=lambda factor: _timestamp({"timestamp": factor.get("effective_from")}) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    totals = {"measured_kg_co2e": 0.0, "estimated_kg_co2e": 0.0}
    by_device: dict[str, dict[str, float]] = defaultdict(lambda: {"measured_kg_co2e": 0.0, "estimated_kg_co2e": 0.0})
    by_department: dict[str, dict[str, float]] = defaultdict(lambda: {"measured_kg_co2e": 0.0, "estimated_kg_co2e": 0.0})
    missing_factor_count = 0
    excluded_cpu_package_count = 0
    excluded_unclassified_count = 0
    calculated_count = 0
    used_factors: dict[str, dict[str, Any]] = {}

    for record in records:
        measurement_type = record.get("measurement_type", "unclassified")
        energy_kwh = _energy_kwh(record)
        if measurement_type == "measured_cpu_package":
            excluded_cpu_package_count += 1
            continue
        if measurement_type not in WHOLE_DEVICE_TYPES or energy_kwh is None:
            if energy_kwh is not None:
                excluded_unclassified_count += 1
            continue

        timestamp = _timestamp(record)
        active = next(
            (
                factor for factor in active_factors
                if timestamp
                and (factor_time := _timestamp({"timestamp": factor.get("effective_from")})) is not None
                and factor_time <= timestamp
                and (
                    not factor.get("effective_to")
                    or (
                        (end_time := _timestamp({"timestamp": factor["effective_to"]})) is not None
                        and end_time >= timestamp
                    )
                )
            ),
            None,
        )
        if active is None:
            missing_factor_count += 1
            continue

        category = "measured_kg_co2e" if measurement_type == "measured_whole_device" else "estimated_kg_co2e"
        kg_co2e = energy_kwh * float(active["grams_co2e_per_kwh"]) / 1000
        totals[category] += kg_co2e
        calculated_count += 1
        used_factors[str(active.get("_id", active.get("effective_from")))] = active

        device = record.get("device_id") or record.get("device_name") or "Unknown device"
        by_device[device][category] += kg_co2e
        department = record.get("department")
        if department:
            by_department[department][category] += kg_co2e

    return {
        "region": region,
        "measured_kg_co2e": round(totals["measured_kg_co2e"], 6),
        "estimated_kg_co2e": round(totals["estimated_kg_co2e"], 6),
        "total_kg_co2e": round(sum(totals.values()), 6),
        "calculated_record_count": calculated_count,
        "missing_factor_record_count": missing_factor_count,
        "excluded_cpu_package_record_count": excluded_cpu_package_count,
        "excluded_unclassified_record_count": excluded_unclassified_count,
        "factor_sources": sorted({factor["source"] for factor in used_factors.values()}),
        "factors_used": [
            {
                "region": factor["region"],
                "grams_co2e_per_kwh": factor["grams_co2e_per_kwh"],
                "source": factor["source"],
                "effective_from": factor["effective_from"],
                "effective_to": factor.get("effective_to"),
                "methodology": factor["methodology"],
            }
            for factor in used_factors.values()
        ],
        "by_device": [{"device_id": key, **value} for key, value in sorted(by_device.items())],
        "by_department": [{"department": key, **value} for key, value in sorted(by_department.items())],
        "methodology": "kWh × gCO2e/kWh ÷ 1000; CPU-package and unclassified energy are excluded.",
        "status": "calculated" if calculated_count else "missing_factor" if missing_factor_count else "no_eligible_energy",
    }
