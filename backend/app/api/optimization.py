from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pymongo.errors import PyMongoError

from app.api.analytics import organization_records
from app.api.dependencies import get_current_user
from app.api.storage import collection_for_api
from app.schemas.optimization import (
    SimulationRequest,
    SustainabilityReportRequest,
)
from app.services.analytics import carbon_summary, energy_summary
from app.services.green_score_service import calculate_green_score
from app.services.simulation_service import simulate_scenario
from app.services.sustainability_report import build_sustainability_pdf


router = APIRouter(tags=["Optimization and sustainability reports"])
MAX_HISTORY = 500


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in record.items()
        if key not in {"_id", "organization_id", "created_by"}
    }


async def _green_score_inputs(
    organization_id: str,
    start: datetime | None,
    end: datetime | None,
    region: str | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    energy = await organization_records("energy_records", organization_id, start, end)
    telemetry = await organization_records("device_telemetry", organization_id, start, end)
    devices_collection = await collection_for_api("devices")
    recommendations_collection = await collection_for_api("recommendations")
    try:
        devices = await devices_collection.find(
            {"organization_id": organization_id}
        ).to_list(length=5000)
        recommendations = await recommendations_collection.find(
            {"organization_id": organization_id}
        ).to_list(length=5000)
        factors = []
        if region:
            factor_collection = await collection_for_api("emission_factors")
            factors = await factor_collection.find(
                {"organization_id": organization_id, "region": region}
            ).to_list(length=500)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Optimization data is unavailable.") from exc
    return energy, telemetry, devices, recommendations, factors


@router.get("/green-score")
async def current_green_score(
    region: str | None = Query(default=None, min_length=2, max_length=80),
    user: dict = Depends(get_current_user),
):
    normalized_region = region.strip() if region else None
    energy, telemetry, devices, recommendations, factors = await _green_score_inputs(
        user["organization_id"], None, None, normalized_region
    )
    return calculate_green_score(
        energy, telemetry, devices, recommendations, factors, normalized_region
    )


@router.post("/green-score/snapshots")
async def save_green_score_snapshot(
    region: str | None = Query(default=None, min_length=2, max_length=80),
    user: dict = Depends(get_current_user),
):
    normalized_region = region.strip() if region else None
    energy, telemetry, devices, recommendations, factors = await _green_score_inputs(
        user["organization_id"], None, None, normalized_region
    )
    score = calculate_green_score(
        energy, telemetry, devices, recommendations, factors, normalized_region
    )
    now = datetime.now(timezone.utc)
    snapshot = {
        **score,
        "_id": str(uuid4()),
        "organization_id": user["organization_id"],
        "created_by": str(user["_id"]),
        "created_at": now,
    }
    collection = await collection_for_api("green_score_history")
    try:
        await collection.insert_one(snapshot)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Green IT Score snapshot could not be stored.") from exc
    return _public(snapshot)


@router.get("/green-score/history")
async def green_score_history(
    limit: int = Query(default=30, ge=1, le=MAX_HISTORY),
    user: dict = Depends(get_current_user),
):
    collection = await collection_for_api("green_score_history")
    try:
        records = await collection.find(
            {"organization_id": user["organization_id"]}
        ).sort("created_at", -1).limit(limit).to_list(length=limit)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Green IT Score history is unavailable.") from exc
    return {"snapshots": [_public(record) for record in records]}


@router.post("/simulations")
async def create_simulation(
    payload: SimulationRequest,
    user: dict = Depends(get_current_user),
):
    if payload.start and payload.end and payload.start > payload.end:
        raise HTTPException(status_code=422, detail="Start time must be before end time.")
    organization_id = user["organization_id"]
    records = await organization_records(
        "energy_records", organization_id, payload.start, payload.end
    )
    factors = []
    if payload.region:
        factor_collection = await collection_for_api("emission_factors")
        try:
            factors = await factor_collection.find(
                {"organization_id": organization_id, "region": payload.region}
            ).to_list(length=500)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Emission factors are unavailable.") from exc
    try:
        result = simulate_scenario(records, factors, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    now = datetime.now(timezone.utc)
    record = {
        **result,
        "simulation_id": str(uuid4()),
        "organization_id": organization_id,
        "created_by": str(user["_id"]),
        "created_at": now,
        "scenario": payload.model_dump(),
    }
    collection = await collection_for_api("simulations")
    try:
        await collection.insert_one(record)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Simulation could not be saved.") from exc
    return _public(record)


@router.get("/simulations")
async def list_simulations(
    limit: int = Query(default=30, ge=1, le=MAX_HISTORY),
    user: dict = Depends(get_current_user),
):
    collection = await collection_for_api("simulations")
    try:
        records = await collection.find(
            {"organization_id": user["organization_id"]}
        ).sort("created_at", -1).limit(limit).to_list(length=limit)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Simulation history is unavailable.") from exc
    return {"simulations": [_public(record) for record in records]}


@router.get("/simulations/{simulation_id}")
async def get_simulation(
    simulation_id: str,
    user: dict = Depends(get_current_user),
):
    collection = await collection_for_api("simulations")
    try:
        record = await collection.find_one(
            {
                "organization_id": user["organization_id"],
                "simulation_id": simulation_id,
            }
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Simulation history is unavailable.") from exc
    if record is None:
        raise HTTPException(status_code=404, detail="Simulation not found.")
    return _public(record)


@router.post("/reports")
async def create_sustainability_report(
    payload: SustainabilityReportRequest,
    user: dict = Depends(get_current_user),
):
    if payload.start and payload.end and payload.start > payload.end:
        raise HTTPException(status_code=422, detail="Start time must be before end time.")
    organization_id = user["organization_id"]
    energy_records = await organization_records(
        "energy_records", organization_id, payload.start, payload.end
    )
    region = payload.region.strip() if payload.region else None
    factors = []
    if region:
        factor_collection = await collection_for_api("emission_factors")
        try:
            factors = await factor_collection.find(
                {"organization_id": organization_id, "region": region}
            ).to_list(length=500)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Emission factors are unavailable.") from exc
    energy, telemetry, devices, recommendations, score_factors = await _green_score_inputs(
        organization_id, payload.start, payload.end, region
    )
    score = calculate_green_score(
        energy, telemetry, devices, recommendations, score_factors, region
    )
    now = datetime.now(timezone.utc)
    report = {
        "report_id": str(uuid4()),
        "organization_id": organization_id,
        "created_by": str(user["_id"]),
        "created_at": now,
        "reporting_period": {
            "start": payload.start.isoformat() if payload.start else None,
            "end": payload.end.isoformat() if payload.end else None,
        },
        "region": region,
        "energy": energy_summary(energy_records),
        "carbon": carbon_summary(energy_records, factors, region) if region else None,
        "green_score": score,
        "measurement_quality": {
            "measured_and_estimated_energy_are_separated": True,
            "cpu_package_is_not_whole_device_energy": True,
            "unclassified_energy_is_not_attributed": True,
        },
    }
    collection = await collection_for_api("sustainability_reports")
    try:
        await collection.insert_one(report)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Sustainability report could not be saved.") from exc
    return {
        "report_id": report["report_id"],
        "created_at": now,
        "reporting_period": report["reporting_period"],
        "region": region,
        "measurement_quality": report["measurement_quality"],
    }


@router.get("/reports")
async def list_sustainability_reports(
    limit: int = Query(default=30, ge=1, le=MAX_HISTORY),
    user: dict = Depends(get_current_user),
):
    collection = await collection_for_api("sustainability_reports")
    try:
        records = await collection.find(
            {"organization_id": user["organization_id"]}
        ).sort("created_at", -1).limit(limit).to_list(length=limit)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Sustainability report history is unavailable.") from exc
    return {
        "reports": [
            {
                "report_id": item["report_id"],
                "created_at": item["created_at"],
                "reporting_period": item["reporting_period"],
                "region": item.get("region"),
            }
            for item in records
        ]
    }


@router.get("/reports/{report_id}/download")
async def download_sustainability_report(
    report_id: str,
    user: dict = Depends(get_current_user),
):
    collection = await collection_for_api("sustainability_reports")
    try:
        report = await collection.find_one(
            {
                "organization_id": user["organization_id"],
                "report_id": report_id,
            }
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Sustainability report is unavailable.") from exc
    if report is None:
        raise HTTPException(status_code=404, detail="Sustainability report not found.")
    content = build_sustainability_pdf(report)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="carbontrace-{report_id}.pdf"'},
    )
