import hashlib
import secrets
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.api.dependencies import get_current_user
from app.api.storage import collection_for_api
from app.config import settings
from app.schemas.monitoring import DeviceRegistrationRequest, TelemetryRequest


router = APIRouter(tags=["Device monitoring"])


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _device_public(device: dict[str, Any]) -> dict[str, Any]:
    result = {
        key: value
        for key, value in device.items()
        if key not in {"_id", "agent_token_hash"}
    }
    last_seen = device.get("last_seen_at")
    if last_seen:
        age_seconds = (datetime.now(timezone.utc) - _utc(last_seen)).total_seconds()
        result["status"] = "online" if age_seconds <= settings.agent_stale_after_seconds else "stale"
    else:
        result["status"] = "registered"
    return result


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@router.post("/agent/register", status_code=201)
async def register_device(
    payload: DeviceRegistrationRequest,
    user: dict = Depends(get_current_user),
):
    organization_id = user["organization_id"]
    token = secrets.token_urlsafe(32)
    devices = await collection_for_api("devices")
    now = datetime.now(timezone.utc)
    device = {
        "organization_id": organization_id,
        "device_id": payload.device_id,
        "hostname": payload.hostname,
        "operating_system": payload.operating_system,
        "agent_version": payload.agent_version,
        "agent_token_hash": _token_hash(token),
        "registered_by": str(user["_id"]),
        "registered_at": now,
        "last_seen_at": None,
        "status": "registered",
    }
    try:
        await devices.update_one(
            {"organization_id": organization_id, "device_id": payload.device_id},
            {"$set": device},
            upsert=True,
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Device registration could not be stored.") from exc
    return {"device_id": payload.device_id, "agent_token": token}


@router.post("/agent/telemetry", status_code=201)
async def receive_telemetry(
    payload: TelemetryRequest,
    x_agent_token: str | None = Header(default=None, alias="X-Agent-Token"),
):
    if not x_agent_token:
        raise HTTPException(status_code=401, detail="Device authentication is required.")

    devices = await collection_for_api("devices")
    token_hash = _token_hash(x_agent_token)
    try:
        device = await devices.find_one(
            {"device_id": payload.device_id, "agent_token_hash": token_hash}
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Device storage is unavailable.") from exc
    if not device:
        raise HTTPException(status_code=401, detail="Invalid device token.")

    timestamp = _utc(payload.timestamp)
    timestamp_key = timestamp.isoformat()
    record_id = hashlib.sha256(
        f"{device['organization_id']}|{payload.device_id}|{timestamp_key}".encode("utf-8")
    ).hexdigest()
    telemetry = payload.model_dump()
    telemetry.update(
        {
            "organization_id": device["organization_id"],
            "timestamp": timestamp,
            "record_id": record_id,
            "measurement_scope": "CPU package" if payload.cpu_energy_joules is not None else "unavailable",
        }
    )
    collection = await collection_for_api("device_telemetry")
    duplicate = False
    try:
        await collection.insert_one(telemetry)
    except DuplicateKeyError:
        duplicate = True
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Telemetry could not be stored.") from exc

    now = datetime.now(timezone.utc)
    try:
        await devices.update_one(
            {"organization_id": device["organization_id"], "device_id": payload.device_id},
            {"$set": {"last_seen_at": now, "status": "online"}},
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Device status could not be updated.") from exc
    if payload.cpu_energy_joules is not None:
        energy_records = await collection_for_api("energy_records")
        energy_record = {
            "record_id": record_id,
            "organization_id": device["organization_id"],
            "device_id": payload.device_id,
            "device_name": device["hostname"],
            "timestamp": timestamp,
            "cpu_utilization_percent": payload.cpu_utilization_percent,
            "memory_utilization_percent": payload.memory_utilization_percent,
            "cpu_energy_joules": payload.cpu_energy_joules,
            "energy_kwh": payload.cpu_energy_joules / 3_600_000,
            "measurement_type": "measured_cpu_package",
            "source_file_id": None,
            "source": "device_agent",
            "created_at": now,
        }
        try:
            await energy_records.insert_one(energy_record)
        except DuplicateKeyError:
            pass
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="CPU telemetry could not be persisted.") from exc

    return {
        "device_id": payload.device_id,
        "status": "duplicate" if duplicate else "accepted",
        "record_id": record_id,
    }


@router.get("/devices")
async def list_devices(user: dict = Depends(get_current_user)):
    devices = await collection_for_api("devices")
    try:
        cursor = devices.find({"organization_id": user["organization_id"]}).sort("last_seen_at", -1).limit(500)
        results = await cursor.to_list(length=500)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Device storage is unavailable.") from exc
    return {"devices": [_device_public(device) for device in results]}


@router.get("/devices/{device_id}")
async def get_device(device_id: str, user: dict = Depends(get_current_user)):
    devices = await collection_for_api("devices")
    try:
        device = await devices.find_one(
            {"organization_id": user["organization_id"], "device_id": device_id}
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Device storage is unavailable.") from exc
    if not device:
        raise HTTPException(status_code=404, detail="Device not found.")
    return _device_public(device)


@router.get("/devices/{device_id}/telemetry")
async def list_device_telemetry(
    device_id: str,
    limit: int = Query(default=100, ge=1, le=1000),
    user: dict = Depends(get_current_user),
):
    devices = await collection_for_api("devices")
    try:
        device = await devices.find_one(
            {"organization_id": user["organization_id"], "device_id": device_id}
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Device storage is unavailable.") from exc
    if not device:
        raise HTTPException(status_code=404, detail="Device not found.")
    telemetry = await collection_for_api("device_telemetry")
    try:
        cursor = telemetry.find(
            {"organization_id": user["organization_id"], "device_id": device_id}
        ).sort("timestamp", -1).limit(limit)
        records = await cursor.to_list(length=limit)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Telemetry storage is unavailable.") from exc
    return {
        "device_id": device_id,
        "telemetry": [
            {key: value for key, value in record.items() if key != "_id"}
            for record in records
        ],
    }
