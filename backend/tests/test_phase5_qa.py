from datetime import datetime, timedelta, timezone
import math
import random

import pytest

from app.services.anomaly_detection import detect_anomalies


def _daily_energy_series(*, inject_spike: bool) -> list[dict]:
    random.seed(17)
    start = datetime(2026, 6, 1, tzinfo=timezone.utc)
    records = []
    for index in range(96):
        record = {
            "device_id": "qa-device",
            "timestamp": start + timedelta(minutes=15 * index),
            "energy_kwh": (
                0.06
                + 0.008 * math.sin(2 * math.pi * index / 96)
                + random.uniform(-0.002, 0.002)
            ),
            "measurement_type": "measured_whole_device",
            "cpu_utilization_percent": min(
                100,
                max(
                    0,
                    35
                    + 18 * math.sin(2 * math.pi * index / 24)
                    + random.uniform(-4, 4),
                ),
            ),
            "memory_utilization_percent": 55 + random.uniform(-3, 3),
        }
        if inject_spike and index == 72:
            record["energy_kwh"] = 0.42
            record["cpu_utilization_percent"] = 97
        records.append(record)
    return records


def test_realistic_daily_energy_spike_is_found_with_scope_evidence():
    result = detect_anomalies(_daily_energy_series(inject_spike=True), [], [])
    findings = [
        item
        for item in result["investigations"]
        if item["resource_type"] == "device"
        and item["metric"] == "measured_whole_device_energy_kwh"
    ]
    assert any(item["observed_value"] == pytest.approx(0.42) for item in findings)
    assert all(
        item["supporting_evidence"]["measurement_type"] == "measured_whole_device"
        for item in findings
    )


def test_realistic_nominal_daily_series_has_no_isolation_forest_findings():
    result = detect_anomalies(_daily_energy_series(inject_spike=False), [], [])
    assert result["investigations"] == []


def test_minimum_sample_boundary_is_reported_for_short_energy_series():
    short_series = [
        {
            "device_id": "qa-device",
            "timestamp": datetime(2026, 6, 1, tzinfo=timezone.utc) + timedelta(minutes=index),
            "energy_kwh": 0.05,
            "measurement_type": "measured_whole_device",
        }
        for index in range(4)
    ]
    result = detect_anomalies(short_series, [], [])
    assert result["anomaly_count"] == 0
    assert result["insufficient_data"][0]["sample_count"] == 4
    assert result["insufficient_data"][0]["minimum_samples"] == 20


def test_isolated_spike_creates_no_duplicate_investigations():
    result = detect_anomalies(_daily_energy_series(inject_spike=True), [], [])
    energy_findings = [
        item for item in result["investigations"]
        if item["metric"] == "measured_whole_device_energy_kwh"
    ]
    fingerprints = [item["fingerprint"] for item in energy_findings]
    assert len(fingerprints) == len(set(fingerprints))
    assert sum(item["observed_value"] == pytest.approx(0.42) for item in energy_findings) == 1


def test_multiple_genuine_spikes_are_detected():
    start = datetime(2026, 6, 1, tzinfo=timezone.utc)
    records = []
    for index in range(40):
        energy = 10.0 if index not in {12, 27} else 40.0
        records.append({
            "device_id": "multi-spike",
            "timestamp": start + timedelta(minutes=15 * index),
            "energy_kwh": energy,
            "measurement_type": "measured_whole_device",
        })
    result = detect_anomalies(records, [], [])
    energy = [
        item for item in result["investigations"]
        if item["metric"] == "measured_whole_device_energy_kwh"
    ]
    assert {item["observed_value"] for item in energy} >= {40.0}


def test_constant_value_series_has_no_anomalies():
    start = datetime(2026, 6, 1, tzinfo=timezone.utc)
    records = [
        {
            "device_id": "constant",
            "timestamp": start + timedelta(minutes=15 * index),
            "energy_kwh": 7.5,
            "measurement_type": "measured_whole_device",
        }
        for index in range(40)
    ]
    result = detect_anomalies(records, [], [])
    assert result["anomaly_count"] == 0


def test_missing_values_and_small_series_are_handled():
    start = datetime(2026, 6, 1, tzinfo=timezone.utc)
    records = [
        {
            "device_id": "missing",
            "timestamp": start + timedelta(minutes=15 * index),
            "energy_kwh": None if index % 7 == 0 else 5.0,
            "measurement_type": "measured_whole_device",
        }
        for index in range(20)
    ]
    result = detect_anomalies(records, [], [])
    assert result["anomaly_count"] == 0
    assert all(item["sample_count"] == 17 for item in result["insufficient_data"])

    very_small = [{"device_id": "tiny", "timestamp": start, "cpu_utilization_percent": 95}]
    result = detect_anomalies([], [], very_small)
    assert result["anomaly_count"] == 0
    assert result["insufficient_data"]


def test_cpu_only_and_energy_only_series_are_separated():
    start = datetime(2026, 6, 1, tzinfo=timezone.utc)
    cpu_only = [
        {
            "device_id": "cpu-device",
            "timestamp": start + timedelta(minutes=15 * index),
            "cpu_utilization_percent": 95 if index == 19 else 30,
        }
        for index in range(20)
    ]
    cpu_result = detect_anomalies([], [], cpu_only)
    assert cpu_result["anomaly_count"] >= 1
    assert all(item["anomaly_category"] == "utilization" for item in cpu_result["investigations"])
    assert all("not a direct energy measurement" in item["supporting_evidence"]["interpretation"] for item in cpu_result["investigations"])

    energy_only = [
        {
            "device_id": "energy-device",
            "timestamp": start + timedelta(minutes=15 * index),
            "energy_kwh": 100 if index == 19 else 10,
            "measurement_type": "measured_whole_device",
        }
        for index in range(20)
    ]
    energy_result = detect_anomalies(energy_only, [], [])
    assert any(
        item["metric"] == "measured_whole_device_energy_kwh"
        for item in energy_result["investigations"]
    )
