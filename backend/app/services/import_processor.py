import hashlib
import json
import math
import re
from datetime import datetime, timezone
from io import BytesIO
from typing import Any

import pandas as pd


FIELD_ALIASES = {
    "device_name": ("device name", "machine name", "host name", "hostname", "computer"),
    "device_id": ("device id", "machine id", "asset id", "asset tag", "device identifier"),
    "timestamp": ("timestamp", "date time", "datetime", "date", "recorded at", "time"),
    "cpu_utilization_percent": ("cpu utilization", "cpu usage", "cpu percent", "cpu usage percent"),
    "memory_utilization_percent": ("memory utilization", "memory usage", "ram usage", "memory percent"),
    "gpu_utilization_percent": ("gpu utilization", "gpu usage", "gpu percent"),
    "cpu_energy_joules": ("cpu package energy joules", "cpu energy joules", "processor energy joules"),
    "energy_kwh": ("energy kwh", "energy consumption kwh", "electricity kwh", "consumption kwh"),
    "energy_wh": ("energy wh", "energy consumption wh", "electricity wh", "consumption wh"),
    "energy_joules": ("energy joules", "energy j", "energy consumed joules"),
    "application_name": ("application", "application name", "app name", "process name"),
    "power_source": ("power source", "power mode", "battery ac"),
    "measurement_type": ("measurement type", "energy measurement type", "measurement scope"),
    "department": ("department", "business unit", "team"),
    "idle_seconds": ("idle seconds", "idle time seconds", "idle duration seconds"),
}
MAPPABLE_FIELDS = set(FIELD_ALIASES)
NUMERIC_FIELDS = {
    "cpu_utilization_percent",
    "memory_utilization_percent",
    "gpu_utilization_percent",
    "cpu_energy_joules",
    "energy_kwh",
    "energy_wh",
    "energy_joules",
    "idle_seconds",
}
MEASUREMENT_TYPES = {
    "measured_whole_device",
    "estimated_whole_device",
    "measured_cpu_package",
    "unclassified",
}


def normalize_column(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value).strip().lower()).strip()


def detect_mapping(columns: list[str]) -> dict[str, str]:
    normalized = {column: normalize_column(column) for column in columns}
    mapping: dict[str, str] = {}
    for field, aliases in FIELD_ALIASES.items():
        candidates = {normalize_column(field), *(normalize_column(alias) for alias in aliases)}
        match = next((column for column, name in normalized.items() if name in candidates), None)
        if match is not None:
            mapping[field] = match
    return mapping


def get_sheet_names(filename: str, content: bytes) -> list[str]:
    if filename.lower().endswith(".csv"):
        return ["CSV"]
    with pd.ExcelFile(BytesIO(content)) as workbook:
        return workbook.sheet_names


def read_sheet(
    filename: str,
    content: bytes,
    sheet_name: str | None,
    row_limit: int,
) -> pd.DataFrame:
    suffix = filename.lower().rsplit(".", 1)[-1]
    stream = BytesIO(content)
    if suffix == "csv":
        if sheet_name not in (None, "CSV"):
            raise ValueError("CSV uploads only have the CSV sheet.")
        return pd.read_csv(stream, dtype=object, nrows=row_limit + 1)
    if sheet_name is None:
        names = get_sheet_names(filename, content)
        if not names:
            raise ValueError("The workbook contains no worksheets.")
        sheet_name = names[0]
    return pd.read_excel(stream, sheet_name=sheet_name, dtype=object, nrows=row_limit + 1)


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _string_value(value: Any) -> str | None:
    if _is_missing(value):
        return None
    result = str(value).strip()
    return result or None


def _number(value: Any, field: str, row_number: int, errors: list[dict[str, Any]]) -> float | None:
    if _is_missing(value):
        return None
    try:
        number = float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        errors.append({"row": row_number, "field": field, "message": "Must be a numeric value."})
        return None
    if not math.isfinite(number):
        errors.append({"row": row_number, "field": field, "message": "Must be a finite number."})
        return None
    if field.endswith("_percent") and not 0 <= number <= 100:
        errors.append({"row": row_number, "field": field, "message": "Must be between 0 and 100."})
        return None
    if number < 0:
        errors.append({"row": row_number, "field": field, "message": "Cannot be negative."})
        return None
    return number


def _timestamp(value: Any, row_number: int, errors: list[dict[str, Any]]) -> datetime | None:
    if _is_missing(value):
        errors.append({"row": row_number, "field": "timestamp", "message": "Timestamp is required."})
        return None
    parsed = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(parsed):
        errors.append({"row": row_number, "field": "timestamp", "message": "Timestamp is not a valid date/time."})
        return None
    return parsed.to_pydatetime()


def _measurement_type(value: Any, default: str, row_number: int, errors: list[dict[str, Any]]) -> str:
    if _is_missing(value):
        return default
    label = normalize_column(value).replace(" ", "_")
    aliases = {
        "measured": "measured_whole_device",
        "whole_device": "measured_whole_device",
        "measured_whole_device": "measured_whole_device",
        "estimated": "estimated_whole_device",
        "estimated_whole_device": "estimated_whole_device",
        "cpu_package": "measured_cpu_package",
        "measured_cpu_package": "measured_cpu_package",
        "unclassified": "unclassified",
    }
    result = aliases.get(label)
    if result is None or result not in MEASUREMENT_TYPES:
        errors.append({"row": row_number, "field": "measurement_type", "message": "Unsupported measurement type."})
        return "unclassified"
    return result


def standardize_dataframe(
    frame: pd.DataFrame,
    mapping: dict[str, str],
    organization_id: str,
    source_file_id: str,
    measurement_type_default: str = "unclassified",
) -> dict[str, Any]:
    unknown_fields = set(mapping) - MAPPABLE_FIELDS
    if unknown_fields:
        raise ValueError(f"Unsupported mapping field(s): {', '.join(sorted(unknown_fields))}")
    unknown_columns = set(mapping.values()) - set(frame.columns)
    if unknown_columns:
        raise ValueError(f"Mapping refers to missing column(s): {', '.join(sorted(unknown_columns))}")
    if measurement_type_default not in MEASUREMENT_TYPES:
        raise ValueError("Unsupported default measurement type.")

    errors: list[dict[str, Any]] = []
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    duplicate_count = 0
    missing_counts = {field: 0 for field in MAPPABLE_FIELDS}

    for offset, raw in enumerate(frame.to_dict(orient="records"), start=2):
        row_errors: list[dict[str, Any]] = []
        record: dict[str, Any] = {
            "device_name": _string_value(raw.get(mapping.get("device_name", ""))),
            "device_id": _string_value(raw.get(mapping.get("device_id", ""))),
            "timestamp": _timestamp(raw.get(mapping.get("timestamp", "")), offset, row_errors),
            "cpu_utilization_percent": _number(raw.get(mapping.get("cpu_utilization_percent", "")), "cpu_utilization_percent", offset, row_errors),
            "memory_utilization_percent": _number(raw.get(mapping.get("memory_utilization_percent", "")), "memory_utilization_percent", offset, row_errors),
            "gpu_utilization_percent": _number(raw.get(mapping.get("gpu_utilization_percent", "")), "gpu_utilization_percent", offset, row_errors),
            "cpu_energy_joules": _number(raw.get(mapping.get("cpu_energy_joules", "")), "cpu_energy_joules", offset, row_errors),
            "energy_kwh": _number(raw.get(mapping.get("energy_kwh", "")), "energy_kwh", offset, row_errors),
            "energy_wh": _number(raw.get(mapping.get("energy_wh", "")), "energy_wh", offset, row_errors),
            "energy_joules": _number(raw.get(mapping.get("energy_joules", "")), "energy_joules", offset, row_errors),
            "application_name": _string_value(raw.get(mapping.get("application_name", ""))),
            "power_source": _string_value(raw.get(mapping.get("power_source", ""))),
            "department": _string_value(raw.get(mapping.get("department", ""))),
            "idle_seconds": _number(raw.get(mapping.get("idle_seconds", "")), "idle_seconds", offset, row_errors),
        }
        type_column = mapping.get("measurement_type")
        record["measurement_type"] = _measurement_type(
            raw.get(type_column) if type_column else None,
            measurement_type_default,
            offset,
            row_errors,
        )
        if record["energy_kwh"] is None:
            if record["energy_wh"] is not None:
                record["energy_kwh"] = record["energy_wh"] / 1000
            elif record["energy_joules"] is not None:
                record["energy_kwh"] = record["energy_joules"] / 3_600_000
            elif record["cpu_energy_joules"] is not None:
                record["energy_kwh"] = record["cpu_energy_joules"] / 3_600_000
        if (
            record["cpu_energy_joules"] is not None
            and record["energy_wh"] is None
            and record["energy_joules"] is None
            and mapping.get("energy_kwh") is None
        ):
            record["measurement_type"] = "measured_cpu_package"

        if not (record["device_id"] or record["device_name"] or record["application_name"]):
            row_errors.append({"row": offset, "field": "device_id", "message": "Provide a device or application identifier."})
        has_measurement = any(
            mapping.get(field) is not None and not _is_missing(raw.get(mapping[field]))
            for field in (
                "cpu_utilization_percent",
                "memory_utilization_percent",
                "gpu_utilization_percent",
                "cpu_energy_joules",
                "energy_kwh",
                "energy_wh",
                "energy_joules",
            )
        )
        if not has_measurement:
            row_errors.append({"row": offset, "field": "energy_kwh", "message": "Provide at least one energy or utilization measurement."})

        for field in MAPPABLE_FIELDS:
            source_column = mapping.get(field)
            if source_column is None or _is_missing(raw.get(source_column)):
                missing_counts[field] += 1

        if row_errors:
            errors.extend(row_errors)
            continue

        record.update(
            {
                "organization_id": organization_id,
                "source_file_id": source_file_id,
                "created_at": datetime.now(timezone.utc),
            }
        )
        identity = {
            key: value
            for key, value in record.items()
            if key not in {"source_file_id", "created_at", "organization_id"}
        }
        record_id = hashlib.sha256(
            json.dumps(identity, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        ).hexdigest()
        if record_id in seen:
            duplicate_count += 1
            continue
        seen.add(record_id)
        record["record_id"] = record_id
        records.append(record)

    return {
        "records": records,
        "errors": errors[:200],
        "error_count": len(errors),
        "duplicate_count": duplicate_count,
        "missing_counts": missing_counts,
        "row_count": len(frame),
    }
