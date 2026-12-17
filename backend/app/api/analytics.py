from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import PyMongoError

from app.api.dependencies import get_current_user
from app.api.storage import collection_for_api
from app.schemas.imports import EmissionFactorRequest
from app.services.analytics import carbon_summary, device_summaries, energy_summary


router = APIRouter(prefix="/analytics", tags=["Energy and carbon analytics"])
MAX_ANALYTICS_RECORDS = 100000


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _record_time(record: dict[str, Any]) -> datetime | None:
    value = record.get("timestamp")
    if isinstance(value, datetime):
        return _utc(value)
    if isinstance(value, str):
        try:
            return _utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


async def organization_records(
    collection_name: str,
    organization_id: str,
    start: datetime | None,
    end: datetime | None,
    *,
    limit: int = MAX_ANALYTICS_RECORDS,
    device_id: str | None = None,
    department: str | None = None,
) -> list[dict[str, Any]]:
    collection = await collection_for_api(collection_name)
    try:
        cursor = collection.find({"organization_id": organization_id}).sort("timestamp", -1).limit(limit + 1)
        records = await cursor.to_list(length=limit + 1)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Analytics data is unavailable.") from exc
    if len(records) > limit:
        raise HTTPException(status_code=413, detail=f"Query exceeds the {limit} record limit.")
    if start or end:
        start_utc = _utc(start) if start else None
        end_utc = _utc(end) if end else None
        records = [
            record for record in records
            if (timestamp := _record_time(record)) is not None
            and (start_utc is None or timestamp >= start_utc)
            and (end_utc is None or timestamp <= end_utc)
        ]
    if device_id:
        records = [record for record in records if record.get("device_id") == device_id]
    if department:
        normalized_department = department.strip().casefold()
        records = [
            record for record in records
            if str(record.get("department") or "").strip().casefold() == normalized_department
        ]
    return records


@router.get("/energy")
async def get_energy_analytics(
    start: datetime | None = None,
    end: datetime | None = None,
    device_id: str | None = Query(default=None, max_length=128),
    department: str | None = Query(default=None, max_length=120),
    user: dict = Depends(get_current_user),
):
    if start and end and _utc(start) > _utc(end):
        raise HTTPException(status_code=422, detail="Start time must be before end time.")
    records = await organization_records(
        "energy_records",
        user["organization_id"],
        start,
        end,
        device_id=device_id,
        department=department,
    )
    result = energy_summary(records)
    result["available_departments"] = sorted(
        {
            str(record["department"]).strip()
            for record in records
            if record.get("department") and str(record["department"]).strip()
        },
        key=str.casefold,
    )
    return result


@router.get("/devices")
async def get_device_analytics(
    start: datetime | None = None,
    end: datetime | None = None,
    device_id: str | None = Query(default=None, max_length=128),
    department: str | None = Query(default=None, max_length=120),
    user: dict = Depends(get_current_user),
):
    if start and end and _utc(start) > _utc(end):
        raise HTTPException(status_code=422, detail="Start time must be before end time.")
    energies = await organization_records(
        "energy_records",
        user["organization_id"],
        start,
        end,
        device_id=device_id,
        department=department,
    )
    telemetry = await organization_records(
        "device_telemetry",
        user["organization_id"],
        start,
        end,
        device_id=device_id,
        department=department,
    )
    registered_devices = await collection_for_api("devices")
    try:
        registered_cursor = registered_devices.find({"organization_id": user["organization_id"]})
        registered = await registered_cursor.to_list(length=500)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Device analytics are unavailable.") from exc
    hostname_by_id = {device["device_id"]: device.get("hostname") for device in registered}
    energy_devices = device_summaries(energies)
    telemetry_by_device: dict[str, list[dict[str, Any]]] = {}
    for row in telemetry:
        telemetry_by_device.setdefault(row["device_id"], []).append(row)
    for device in energy_devices:
        samples = telemetry_by_device.pop(device["device_id"], [])
        if samples:
            cpu_values = [sample["cpu_utilization_percent"] for sample in samples if sample.get("cpu_utilization_percent") is not None]
            memory_values = [sample["memory_utilization_percent"] for sample in samples if sample.get("memory_utilization_percent") is not None]
            gpu_values = [sample["gpu_utilization_percent"] for sample in samples if sample.get("gpu_utilization_percent") is not None]
            device.update(
                {
                    "telemetry_samples": len(samples),
                    "device_name": hostname_by_id.get(device["device_id"]) or device.get("device_name"),
                    "average_cpu_percent": round(sum(cpu_values) / len(cpu_values), 2) if cpu_values else device.get("average_cpu_percent"),
                    "average_memory_percent": round(sum(memory_values) / len(memory_values), 2) if memory_values else device.get("average_memory_percent"),
                    "average_gpu_percent": round(sum(gpu_values) / len(gpu_values), 2) if gpu_values else None,
                    "power_source": samples[0].get("power_source"),
                    "uptime_seconds": samples[0].get("uptime_seconds"),
                    "battery_percent": samples[0].get("battery_percent"),
                }
            )
        else:
            device["telemetry_samples"] = 0
    for device_id, samples in telemetry_by_device.items():
        cpu_values = [sample["cpu_utilization_percent"] for sample in samples if sample.get("cpu_utilization_percent") is not None]
        memory_values = [sample["memory_utilization_percent"] for sample in samples if sample.get("memory_utilization_percent") is not None]
        gpu_values = [sample["gpu_utilization_percent"] for sample in samples if sample.get("gpu_utilization_percent") is not None]
        energy_devices.append(
            {
                "device_id": device_id,
                "device_name": hostname_by_id.get(device_id) or device_id,
                "energy_kwh": 0.0,
                "measured_whole_device_kwh": 0.0,
                "estimated_whole_device_kwh": 0.0,
                "cpu_package_kwh": 0.0,
                "average_cpu_percent": round(sum(cpu_values) / len(cpu_values), 2) if cpu_values else None,
                "average_memory_percent": round(sum(memory_values) / len(memory_values), 2) if memory_values else None,
                "average_gpu_percent": round(sum(gpu_values) / len(gpu_values), 2) if gpu_values else None,
                "power_source": samples[0].get("power_source"),
                "uptime_seconds": samples[0].get("uptime_seconds"),
                "battery_percent": samples[0].get("battery_percent"),
                "telemetry_samples": len(samples),
                "measurement_scope": "CPU utilization is not energy consumption.",
            }
        )
    return {"devices": energy_devices, "record_count": len(energies), "telemetry_count": len(telemetry)}


@router.get("/applications")
async def get_application_analytics(
    start: datetime | None = None,
    end: datetime | None = None,
    device_id: str | None = Query(default=None, max_length=128),
    department: str | None = Query(default=None, max_length=120),
    user: dict = Depends(get_current_user),
):
    if start and end and _utc(start) > _utc(end):
        raise HTTPException(status_code=422, detail="Start time must be before end time.")
    records = await organization_records(
        "application_records",
        user["organization_id"],
        start,
        end,
        device_id=device_id,
        department=department,
    )
    result = energy_summary(records)
    return {
        "applications": result["applications"],
        "record_count": len(records),
        "attribution_note": "Only rows with an application name are included; CPU-package and unclassified energy remain separately labelled.",
    }


@router.get("/trends")
async def get_energy_trends(
    start: datetime | None = None,
    end: datetime | None = None,
    device_id: str | None = Query(default=None, max_length=128),
    department: str | None = Query(default=None, max_length=120),
    user: dict = Depends(get_current_user),
):
    if start and end and _utc(start) > _utc(end):
        raise HTTPException(status_code=422, detail="Start time must be before end time.")
    records = await organization_records(
        "energy_records",
        user["organization_id"],
        start,
        end,
        device_id=device_id,
        department=department,
    )
    result = energy_summary(records)
    return {
        "daily": result["daily"],
        "monthly": result["monthly"],
        "measurement_scope": result["energy_scope"],
        "record_count": len(records),
    }


@router.post("/emission-factors")
async def set_emission_factor(
    payload: EmissionFactorRequest,
    user: dict = Depends(get_current_user),
):
    effective_from = _utc(payload.effective_from)
    effective_to = _utc(payload.effective_to) if payload.effective_to else None
    if effective_to is not None and effective_to <= effective_from:
        raise HTTPException(status_code=422, detail="effective_to must be later than effective_from.")
    factors = await collection_for_api("emission_factors")
    organization_id = user["organization_id"]
    factor = {
        "_id": str(uuid4()),
        "organization_id": organization_id,
        "region": payload.region.strip(),
        "grams_co2e_per_kwh": payload.grams_co2e_per_kwh,
        "source": payload.source.strip(),
        "effective_from": effective_from,
        "effective_to": effective_to,
        "methodology": payload.methodology.strip(),
        "created_at": datetime.now(timezone.utc),
        "created_by": str(user["_id"]),
    }
    try:
        await factors.update_one(
            {
                "organization_id": organization_id,
                "region": factor["region"],
                "effective_from": effective_from,
            },
            {"$set": factor},
            upsert=True,
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Emission factor could not be stored.") from exc
    return {key: value for key, value in factor.items() if key != "created_by"}


@router.get("/emission-factors")
async def list_emission_factors(
    region: str | None = None,
    user: dict = Depends(get_current_user),
):
    factors = await collection_for_api("emission_factors")
    query: dict[str, Any] = {"organization_id": user["organization_id"]}
    if region:
        query["region"] = region.strip()
    try:
        cursor = factors.find(query).sort("effective_from", -1).limit(500)
        results = await cursor.to_list(length=500)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Emission factors are unavailable.") from exc
    return {"emission_factors": results}


@router.get("/carbon")
async def get_carbon_analytics(
    region: str = Query(min_length=2, max_length=80),
    start: datetime | None = None,
    end: datetime | None = None,
    device_id: str | None = Query(default=None, max_length=128),
    department: str | None = Query(default=None, max_length=120),
    user: dict = Depends(get_current_user),
):
    if start and end and _utc(start) > _utc(end):
        raise HTTPException(status_code=422, detail="Start time must be before end time.")
    records = await organization_records(
        "energy_records",
        user["organization_id"],
        start,
        end,
        device_id=device_id,
        department=department,
    )
    factors_collection = await collection_for_api("emission_factors")
    try:
        factors = await factors_collection.find(
            {"organization_id": user["organization_id"], "region": region.strip()}
        ).to_list(length=500)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Emission factors are unavailable.") from exc
    result = carbon_summary(records, factors, region.strip())
    result["reporting_period"] = {
        "start": _utc(start).isoformat() if start else None,
        "end": _utc(end).isoformat() if end else None,
    }
    result["measurement_quality"] = {
        "measured_and_estimated_energy_are_separated": True,
        "cpu_package_is_excluded_from_carbon": True,
        "utilization_only_records_are_excluded": True,
    }
    return result


@router.post("/carbon/recalculate")
async def save_carbon_snapshot(
    region: str = Query(min_length=2, max_length=80),
    start: datetime | None = None,
    end: datetime | None = None,
    device_id: str | None = Query(default=None, max_length=128),
    department: str | None = Query(default=None, max_length=120),
    user: dict = Depends(get_current_user),
):
    result = await get_carbon_analytics(region, start, end, device_id, department, user)
    snapshots = await collection_for_api("carbon_records")
    snapshot = {
        "_id": str(uuid4()),
        "organization_id": user["organization_id"],
        "created_by": str(user["_id"]),
        "created_at": datetime.now(timezone.utc),
        **result,
    }
    try:
        await snapshots.insert_one(snapshot)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Carbon snapshot could not be stored.") from exc
    return {key: value for key, value in snapshot.items() if key not in {"_id", "organization_id", "created_by"}}
