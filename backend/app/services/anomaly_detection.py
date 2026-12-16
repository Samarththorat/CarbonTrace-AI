from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import math
from typing import Any
from uuid import uuid4

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest


MINIMUM_STATISTICAL_SAMPLES = 20
MINIMUM_ISOLATION_FOREST_SAMPLES = 20
ROBUST_Z_THRESHOLD = 3.5


def _value(record: dict[str, Any], metric: str) -> float | None:
    value = record.get(metric)
    if value is None and metric == "energy_kwh":
        joules = record.get("cpu_energy_joules")
        if joules is not None:
            value = float(joules) / 3_600_000
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _timestamp(record: dict[str, Any]) -> str | None:
    value = record.get("timestamp")
    if isinstance(value, datetime):
        timestamp = value
    elif isinstance(value, str):
        try:
            timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp.astimezone(timezone.utc).isoformat()


def _series(
    records: list[dict[str, Any]],
    source: str,
    *,
    include_applications: bool = True,
) -> dict[tuple[str, str, str, str, str], list[dict[str, Any]]]:
    groups: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        device_id = str(record.get("device_id") or record.get("device_name") or "")
        if not device_id:
            continue
        timestamp = _timestamp(record)
        if timestamp is None:
            continue
        for metric in ("cpu_utilization_percent", "memory_utilization_percent"):
            value = _value(record, metric)
            if value is not None and value <= 100:
                groups[("utilization", "device", device_id, metric, "percent")].append(
                    {
                        "value": value,
                        "timestamp": timestamp,
                        "measurement_type": "system_utilization",
                        "source": source,
                    }
                )

        energy_kwh = _value(record, "energy_kwh")
        measurement_type = record.get("measurement_type", "unclassified")
        if energy_kwh is None or measurement_type not in {
            "measured_whole_device",
            "estimated_whole_device",
            "measured_cpu_package",
        }:
            continue
        scope_metric = {
            "measured_whole_device": "measured_whole_device_energy_kwh",
            "estimated_whole_device": "estimated_whole_device_energy_kwh",
            "measured_cpu_package": "cpu_package_energy_kwh",
        }[measurement_type]
        observation = {
            "value": energy_kwh,
            "timestamp": timestamp,
            "measurement_type": measurement_type,
            "source": source,
        }
        groups[("device", "device", device_id, scope_metric, "kWh")].append(observation)
        application = record.get("application_name")
        if include_applications and application:
            groups[("application", "application", str(application), scope_metric, "kWh")].append(observation)
        department = record.get("department")
        if department:
            groups[("department", "department", str(department), scope_metric, "kWh")].append(
                observation
            )
    return groups


def _statistical_outliers(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    median = float(np.median(values))
    deviations = np.abs(values - median)
    mad = float(np.median(deviations))
    if mad > 0:
        robust_z = 0.6745 * (values - median) / mad
        return np.abs(robust_z) >= ROBUST_Z_THRESHOLD, robust_z

    first_quartile, third_quartile = np.percentile(values, [25, 75])
    interquartile_range = float(third_quartile - first_quartile)
    if interquartile_range > 0:
        lower = float(first_quartile - 1.5 * interquartile_range)
        upper = float(third_quartile + 1.5 * interquartile_range)
        return (values < lower) | (values > upper), np.zeros(len(values))

    outliers = (values != median) & (deviations > 0)
    return outliers, np.zeros(len(values))


def _parse_timestamp(value: Any) -> datetime | None:
    timestamp = value
    if isinstance(timestamp, str):
        try:
            timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(timestamp, datetime):
        return None
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp.astimezone(timezone.utc)


def _time_aware_baselines(values: np.ndarray, timestamps: list[Any]) -> tuple[np.ndarray, np.ndarray]:
    """
    Compare observations with the median for the same UTC hour when enough
    repeated observations exist. This prevents normal daily cycles from being
    mistaken for point anomalies.
    """
    if len(values) < 48:
        baseline = np.full(len(values), float(np.median(values)), dtype=np.float64)
        return baseline, values - baseline

    hour_buckets: dict[int, list[int]] = defaultdict(list)
    parsed = [_parse_timestamp(timestamp) for timestamp in timestamps]
    for index, timestamp in enumerate(parsed):
        if timestamp is not None:
            hour_buckets[timestamp.hour].append(index)

    baselines = np.full(len(values), float(np.median(values)), dtype=np.float64)
    residuals = np.zeros(len(values), dtype=np.float64)
    global_median = float(np.median(values))
    for indices in hour_buckets.values():
        if len(indices) >= 3:
            bucket_median = float(np.median(values[indices]))
            for index in indices:
                baselines[index] = bucket_median
                residuals[index] = values[index] - bucket_median
        else:
            for index in indices:
                baselines[index] = global_median
                residuals[index] = values[index] - global_median
    for index, timestamp in enumerate(parsed):
        if timestamp is None:
            baselines[index] = global_median
            residuals[index] = values[index] - global_median
    return baselines, residuals


def _severity(deviation_percent: float | None, robust_z: float, isolation_score: bool) -> str:
    absolute_z = abs(robust_z)
    absolute_deviation = abs(deviation_percent) if deviation_percent is not None else 0
    if absolute_z >= 8 or absolute_deviation >= 500:
        return "critical"
    if absolute_z >= 5 or absolute_deviation >= 200:
        return "high"
    if absolute_z >= ROBUST_Z_THRESHOLD or isolation_score:
        return "medium"
    return "low"


def _explanation(category: str, metric: str, measurement_type: str) -> tuple[list[str], str]:
    if category == "utilization":
        if metric == "cpu_utilization_percent":
            return (
                ["A change in workload, scheduled jobs, or process behavior may explain the CPU pattern."],
                "Review authorized process and workload schedules; CPU utilization alone does not establish energy use or waste.",
            )
        return (
            ["A memory-intensive workload or changing application mix may explain the RAM pattern."],
            "Check application memory trends and verify the sample interval and device telemetry.",
        )
    if measurement_type == "measured_cpu_package":
        return (
            ["A CPU workload change or measurement interval difference may explain the package-energy pattern."],
            "Compare CPU package readings with workload and interval metadata; do not treat them as whole-device electricity.",
        )
    if measurement_type == "estimated_whole_device":
        return (
            ["Workload changes or estimation assumptions may explain the estimated-energy pattern."],
            "Review the estimation method and compare with measured whole-device electricity before drawing conclusions.",
        )
    return (
        ["A workload, operating schedule, attribution, or measurement interval change may explain the energy pattern."],
        "Validate the measurement interval and compare with source-meter data before concluding that energy was wasted.",
    )


def detect_anomalies(
    energy_records: list[dict[str, Any]],
    application_records: list[dict[str, Any]],
    telemetry_records: list[dict[str, Any]],
) -> dict[str, Any]:
    grouped = _series(
        energy_records,
        "energy_records",
        include_applications=False,
    )
    for key, observations in _series(application_records, "application_records").items():
        if key[0] == "application":
            grouped[key].extend(observations)
    for key, observations in _series(telemetry_records, "device_telemetry").items():
        if key[0] == "utilization":
            grouped[key].extend(observations)

    investigations: list[dict[str, Any]] = []
    insufficient_data: list[dict[str, Any]] = []
    analyzed_groups = 0
    seen_fingerprints: set[str] = set()
    for (category, resource_type, resource_id, metric, unit), observations in grouped.items():
        if len(observations) < MINIMUM_STATISTICAL_SAMPLES:
            insufficient_data.append(
                {
                    "category": category,
                    "metric": metric,
                    "resource_id": resource_id,
                    "sample_count": len(observations),
                    "minimum_samples": MINIMUM_STATISTICAL_SAMPLES,
                }
            )
            continue

        frame = pd.DataFrame(observations)
        values = frame["value"].to_numpy(dtype=np.float64)
        timestamps = frame["timestamp"].tolist()
        baselines, residual_values = _time_aware_baselines(values, timestamps)
        statistical_flags, robust_z = _statistical_outliers(residual_values)
        isolation_flags = np.zeros(len(values), dtype=bool)
        isolation_scores = np.zeros(len(values), dtype=np.float64)
        if len(values) >= MINIMUM_ISOLATION_FOREST_SAMPLES and np.ptp(residual_values) > 0:
            model = IsolationForest(
                contamination=0.01,
                random_state=17,
                n_estimators=200,
                max_samples="auto",
            )
            isolation_flags = model.fit_predict(residual_values.reshape(-1, 1)) == -1
            isolation_scores = -model.score_samples(residual_values.reshape(-1, 1))
        analyzed_groups += 1

        for index, is_statistical in enumerate(statistical_flags):
            is_isolation = bool(isolation_flags[index])
            if not is_statistical:
                continue
            observed = float(values[index])
            baseline = float(baselines[index])
            deviation = (
                (observed - baseline) / abs(baseline) * 100
                if baseline != 0
                else None
            )
            measurement_type = str(frame.iloc[index]["measurement_type"])
            explanations, next_step = _explanation(category, metric, measurement_type)
            methods = []
            if is_statistical:
                methods.append("median_absolute_deviation")
            if is_isolation:
                methods.append("isolation_forest")
            confidence = "high" if len(methods) == 2 else "medium" if is_statistical else "low"
            timestamp = str(frame.iloc[index]["timestamp"])
            fingerprint_text = "|".join(
                (
                    category,
                    resource_type,
                    resource_id,
                    metric,
                    measurement_type,
                    timestamp,
                    f"{observed:.8f}",
                )
            )
            fingerprint = hashlib.sha256(fingerprint_text.encode("utf-8")).hexdigest()
            if fingerprint in seen_fingerprints:
                continue
            seen_fingerprints.add(fingerprint)
            investigation_id = str(uuid4())
            investigation = {
                "_id": str(uuid4()),
                "investigation_id": investigation_id,
                "fingerprint": fingerprint,
                "anomaly_category": category,
                "metric": metric,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "observed_value": round(observed, 6),
                "baseline_value": round(baseline, 6),
                "unit": unit,
                "deviation_percent": round(deviation, 2) if deviation is not None else None,
                "detected_at": datetime.now(timezone.utc),
                "observation_timestamp": timestamp,
                "severity": _severity(
                    deviation,
                    float(robust_z[index]),
                    is_isolation,
                ),
                "supporting_evidence": {
                    "sample_count": len(values),
                    "baseline_method": (
                        "same-UTC-hour median/MAD residual"
                        if len(values) >= 48
                        else "per-resource median/MAD"
                    ),
                    "detectors": methods,
                    "isolation_score": round(float(isolation_scores[index]), 6)
                    if is_isolation
                    else None,
                    "measurement_type": measurement_type,
                    "source": str(frame.iloc[index]["source"]),
                    "interpretation": (
                        "Utilization is an operational signal, not a direct energy measurement."
                        if category == "utilization"
                        else "An anomaly indicates an unusual pattern, not proof of energy waste."
                    ),
                },
                "possible_explanations": explanations,
                "recommended_next_step": next_step,
                "confidence": confidence,
                "status": "open",
                "notes": [],
            }
            investigations.append(investigation)

    return {
        "investigations": investigations,
        "anomaly_count": len(investigations),
        "analyzed_group_count": analyzed_groups,
        "insufficient_data": insufficient_data,
        "minimum_statistical_samples": MINIMUM_STATISTICAL_SAMPLES,
        "minimum_isolation_forest_samples": MINIMUM_ISOLATION_FOREST_SAMPLES,
        "methodology": (
            "Per-resource median/MAD robust screening; datasets of at least 48 observations "
            "use same-UTC-hour seasonal baselines. Isolation Forest is confirmation-only "
            "(not an independent anomaly trigger) and uses 1% contamination for groups with "
            "at least 20 observations. Anomalies are investigation leads, not proof of waste."
        ),
    }
