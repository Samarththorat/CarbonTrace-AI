from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.api.analytics import organization_records
from app.api.dependencies import get_current_user
from app.api.storage import collection_for_api
from app.schemas.recommendations import RecommendationStatus, RecommendationStatusRequest
from app.services.recommendation_engine import generate_recommendations


router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in record.items()
        if key not in {"_id", "organization_id", "recommendation_key", "created_by"}
    }


async def _load_recommendation(
    collection,
    organization_id: str,
    recommendation_id: str,
) -> dict[str, Any]:
    try:
        record = await collection.find_one(
            {
                "organization_id": organization_id,
                "recommendation_id": recommendation_id,
            }
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Recommendation storage is unavailable.") from exc
    if record is None:
        raise HTTPException(status_code=404, detail="Recommendation not found.")
    return record


@router.post("/generate")
async def generate_organization_recommendations(
    user: dict = Depends(get_current_user),
):
    organization_id = user["organization_id"]
    energy = await organization_records("energy_records", organization_id, None, None)
    telemetry = await organization_records("device_telemetry", organization_id, None, None)
    investigations_collection = await collection_for_api("investigations")
    try:
        investigations = await investigations_collection.find(
            {"organization_id": organization_id, "status": "open"}
        ).to_list(length=5000)
        factors_collection = await collection_for_api("emission_factors")
        factors = await factors_collection.find(
            {"organization_id": organization_id}
        ).to_list(length=500)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Investigation evidence is unavailable.") from exc

    unique_factors = {
        factor.get("grams_co2e_per_kwh")
        for factor in factors
        if isinstance(factor.get("grams_co2e_per_kwh"), (int, float))
        and factor.get("grams_co2e_per_kwh") >= 0
    }
    emission_factor = next(iter(unique_factors)) if len(unique_factors) == 1 else None
    generated = generate_recommendations(
        energy,
        telemetry,
        investigations,
        emission_factor_grams_per_kwh=emission_factor,
    )
    collection = await collection_for_api("recommendations")
    created = 0
    try:
        for recommendation in generated:
            recommendation["organization_id"] = organization_id
            recommendation["recommendation_id"] = str(uuid4())
            recommendation["created_by"] = str(user["_id"])
            recommendation["created_at"] = datetime.now(timezone.utc)
            recommendation["updated_at"] = recommendation["created_at"]
            try:
                await collection.insert_one(recommendation)
                created += 1
            except DuplicateKeyError:
                continue
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Recommendations could not be stored.") from exc
    return {
        "generated_count": len(generated),
        "created_count": created,
        "existing_count": len(generated) - created,
        "recommendations": [_public(item) for item in generated],
        "limitation": (
            "Savings are left unquantified unless a validated action-specific method and "
            "before/after measurement support a calculation."
        ),
    }


@router.get("/summary")
async def recommendation_summary(user: dict = Depends(get_current_user)):
    collection = await collection_for_api("recommendations")
    try:
        records = await collection.find(
            {"organization_id": user["organization_id"]}
        ).to_list(length=5000)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Recommendation history is unavailable.") from exc
    categories: dict[str, int] = {}
    priorities = {"high": 0, "medium": 0, "low": 0}
    energy_savings = 0.0
    carbon_savings = 0.0
    quantified_energy_count = 0
    quantified_carbon_count = 0
    for record in records:
        category = record.get("category", "other")
        categories[category] = categories.get(category, 0) + 1
        if record.get("status") in {"open", "accepted", "in_progress"}:
            priority = record.get("priority")
            if priority in priorities:
                priorities[priority] += 1
        energy_value = record.get("estimated_energy_savings_kwh")
        carbon_value = record.get("estimated_carbon_savings_kg_co2e")
        if isinstance(energy_value, (int, float)):
            energy_savings += energy_value
            quantified_energy_count += 1
        if isinstance(carbon_value, (int, float)):
            carbon_savings += carbon_value
            quantified_carbon_count += 1
    return {
        "total": len(records),
        "active_count": sum(
            record.get("status") in {"open", "accepted", "in_progress"}
            for record in records
        ),
        "by_category": categories,
        "by_priority": priorities,
        "quantified_energy_savings_kwh": round(energy_savings, 6),
        "quantified_carbon_savings_kg_co2e": round(carbon_savings, 6),
        "quantified_energy_recommendation_count": quantified_energy_count,
        "quantified_carbon_recommendation_count": quantified_carbon_count,
    }


@router.get("")
async def list_recommendations(
    category: str | None = Query(default=None, max_length=80),
    status: RecommendationStatus | None = None,
    priority: str | None = Query(default=None, pattern="^(high|medium|low)$"),
    limit: int = Query(default=100, ge=1, le=500),
    user: dict = Depends(get_current_user),
):
    collection = await collection_for_api("recommendations")
    try:
        records = await collection.find(
            {"organization_id": user["organization_id"]}
        ).to_list(length=5000)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Recommendation history is unavailable.") from exc
    filtered = [
        item
        for item in records
        if (category is None or item.get("category") == category)
        and (status is None or item.get("status") == status)
        and (priority is None or item.get("priority") == priority)
    ]
    filtered.sort(
        key=lambda item: item.get("created_at") or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return {
        "recommendations": [_public(item) for item in filtered[:limit]],
        "total": len(filtered),
    }


@router.get("/{recommendation_id}")
async def get_recommendation(
    recommendation_id: str,
    user: dict = Depends(get_current_user),
):
    collection = await collection_for_api("recommendations")
    record = await _load_recommendation(
        collection,
        user["organization_id"],
        recommendation_id,
    )
    return _public(record)


@router.patch("/{recommendation_id}/status")
async def update_recommendation_status(
    recommendation_id: str,
    payload: RecommendationStatusRequest,
    user: dict = Depends(get_current_user),
):
    collection = await collection_for_api("recommendations")
    record = await _load_recommendation(
        collection,
        user["organization_id"],
        recommendation_id,
    )
    notes = list(record.get("notes") or [])
    if payload.note:
        notes.append(
            {
                "note": payload.note,
                "created_at": datetime.now(timezone.utc),
                "created_by": str(user["_id"]),
            }
        )
    try:
        await collection.update_one(
            {
                "organization_id": user["organization_id"],
                "recommendation_id": recommendation_id,
            },
            {
                "$set": {
                    "status": payload.status,
                    "notes": notes,
                    "updated_at": datetime.now(timezone.utc),
                }
            },
        )
        updated = await _load_recommendation(
            collection,
            user["organization_id"],
            recommendation_id,
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Recommendation could not be updated.") from exc
    return _public(updated)
