from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.api.analytics import _utc, organization_records
from app.api.dependencies import get_current_user
from app.api.storage import collection_for_api
from app.schemas.investigations import (
    InvestigationDetectRequest,
    InvestigationReviewRequest,
)
from app.services.anomaly_detection import detect_anomalies


router = APIRouter(prefix="/investigations", tags=["AI investigations"])
MAX_STORED_PER_DETECTION = 500


async def _investigations_collection():
    return await collection_for_api("investigations")


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key not in {"_id", "organization_id", "fingerprint"}}


@router.post("/detect")
async def detect_organization_anomalies(
    payload: InvestigationDetectRequest,
    user: dict = Depends(get_current_user),
):
    if payload.start and payload.end and _utc(payload.start) > _utc(payload.end):
        raise HTTPException(status_code=422, detail="Start time must be before end time.")
    organization_id = user["organization_id"]
    energy = await organization_records(
        "energy_records", organization_id, payload.start, payload.end
    )
    applications = await organization_records(
        "application_records", organization_id, payload.start, payload.end
    )
    telemetry = await organization_records(
        "device_telemetry", organization_id, payload.start, payload.end
    )
    result = detect_anomalies(energy, applications, telemetry)
    findings = result["investigations"]
    stored = 0
    collection = await _investigations_collection()
    try:
        for finding in findings[:MAX_STORED_PER_DETECTION]:
            finding["organization_id"] = organization_id
            try:
                await collection.insert_one(finding)
                stored += 1
            except DuplicateKeyError:
                continue
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Investigations could not be stored.") from exc
    return {
        "detected_count": len(findings),
        "stored_count": stored,
        "duplicate_count": len(findings[:MAX_STORED_PER_DETECTION]) - stored,
        "truncated": len(findings) > MAX_STORED_PER_DETECTION,
        "analyzed_group_count": result["analyzed_group_count"],
        "insufficient_data": result["insufficient_data"],
        "minimum_statistical_samples": result["minimum_statistical_samples"],
        "minimum_isolation_forest_samples": result["minimum_isolation_forest_samples"],
        "methodology": result["methodology"],
    }


@router.get("/summary")
async def investigation_summary(user: dict = Depends(get_current_user)):
    collection = await _investigations_collection()
    try:
        cursor = collection.find({"organization_id": user["organization_id"]}).limit(5000)
        records = await cursor.to_list(length=5000)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Investigation history is unavailable.") from exc
    counts = {severity: 0 for severity in ("critical", "high", "medium", "low")}
    for record in records:
        severity = record.get("severity")
        if severity in counts:
            counts[severity] += 1
    return {
        "total": len(records),
        "open_count": sum(record.get("status") == "open" for record in records),
        "reviewed_count": sum(record.get("status") == "reviewed" for record in records),
        "by_severity": counts,
    }


@router.get("")
async def list_investigations(
    severity: str | None = Query(default=None, pattern="^(critical|high|medium|low)$"),
    device_id: str | None = Query(default=None, max_length=128),
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    user: dict = Depends(get_current_user),
):
    if start and end and _utc(start) > _utc(end):
        raise HTTPException(status_code=422, detail="Start time must be before end time.")
    collection = await _investigations_collection()
    try:
        cursor = collection.find({"organization_id": user["organization_id"]})
        records = await cursor.to_list(length=5000)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Investigation history is unavailable.") from exc
    start_utc = _utc(start) if start else None
    end_utc = _utc(end) if end else None
    filtered = []
    for record in records:
        if severity and record.get("severity") != severity:
            continue
        if device_id and not (
            record.get("resource_type") == "device"
            and record.get("resource_id") == device_id
        ):
            continue
        detected_at = record.get("detected_at")
        if isinstance(detected_at, str):
            try:
                detected_at = datetime.fromisoformat(detected_at.replace("Z", "+00:00"))
            except ValueError:
                detected_at = None
        if isinstance(detected_at, datetime):
            detected_at = _utc(detected_at)
            if start_utc and detected_at < start_utc:
                continue
            if end_utc and detected_at > end_utc:
                continue
        filtered.append(record)
    filtered.sort(
        key=lambda item: item.get("detected_at") or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return {"investigations": [_public(record) for record in filtered[:limit]], "total": len(filtered)}


@router.get("/{investigation_id}")
async def get_investigation(
    investigation_id: str,
    user: dict = Depends(get_current_user),
):
    collection = await _investigations_collection()
    try:
        record = await collection.find_one(
            {
                "organization_id": user["organization_id"],
                "investigation_id": investigation_id,
            }
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Investigation is unavailable.") from exc
    if record is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return _public(record)


@router.patch("/{investigation_id}/review")
async def review_investigation(
    investigation_id: str,
    payload: InvestigationReviewRequest,
    user: dict = Depends(get_current_user),
):
    collection = await _investigations_collection()
    query = {
        "organization_id": user["organization_id"],
        "investigation_id": investigation_id,
    }
    try:
        record = await collection.find_one(query)
        if record is None:
            raise HTTPException(status_code=404, detail="Investigation not found.")
        notes = list(record.get("notes") or [])
        if payload.note:
            notes.append(
                {
                    "note": payload.note,
                    "created_at": datetime.now(timezone.utc),
                    "created_by": str(user["_id"]),
                }
            )
        await collection.update_one(
            query,
            {
                "$set": {
                    "status": payload.status,
                    "reviewed_at": datetime.now(timezone.utc),
                    "notes": notes,
                }
            },
        )
        updated = await collection.find_one(query)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Investigation could not be updated.") from exc
    return _public(updated or record)
