from collections import defaultdict
from math import isfinite
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import PyMongoError

from app.api.analytics import organization_records
from app.api.dependencies import get_current_user
from app.api.storage import collection_for_api
from app.services.analytics import energy_summary


router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
ACTIVE_RECOMMENDATION_STATUSES = {"open", "accepted", "in_progress"}
MAX_RECOMMENDATIONS = 5000


def _public_records(records: list[dict[str, Any]], excluded: set[str]) -> list[dict[str, Any]]:
    return [
        {key: value for key, value in record.items() if key not in excluded}
        for record in records
    ]


def _finite_value(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        return None
    return float(value)


@router.get("")
async def get_dashboard(user: dict = Depends(get_current_user)):
    organization_id = user["organization_id"]
    energy_records = await organization_records("energy_records", organization_id, None, None)
    application_records = await organization_records(
        "application_records", organization_id, None, None
    )
    energy = energy_summary(energy_records)
    applications = energy_summary(application_records)

    devices = await collection_for_api("devices")
    investigations = await collection_for_api("investigations")
    recommendations = await collection_for_api("recommendations")
    organization_query = {"organization_id": organization_id}
    active_recommendation_query = {
        **organization_query,
        "status": {"$in": sorted(ACTIVE_RECOMMENDATION_STATUSES)},
    }

    try:
        device_count = await devices.count_documents(organization_query)
        investigation_count = await investigations.count_documents(organization_query)
        recommendation_count = await recommendations.count_documents(organization_query)
        active_recommendation_count = await recommendations.count_documents(
            active_recommendation_query
        )
        recent_findings = await investigations.find(organization_query).sort(
            "detected_at", -1
        ).limit(5).to_list(length=5)

        recommendation_records = []
        if active_recommendation_count <= MAX_RECOMMENDATIONS:
            recommendation_records = await recommendations.find(
                active_recommendation_query
            ).sort("created_at", -1).limit(MAX_RECOMMENDATIONS).to_list(
                length=MAX_RECOMMENDATIONS
            )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Dashboard data is unavailable.") from exc

    quantified_energy = [
        value for record in recommendation_records
        if (value := _finite_value(record.get("estimated_energy_savings_kwh"))) is not None
    ]
    quantified_carbon = [
        value for record in recommendation_records
        if (value := _finite_value(record.get("estimated_carbon_savings_kg_co2e"))) is not None
    ]
    recommendations_complete = active_recommendation_count <= MAX_RECOMMENDATIONS

    measured_count = sum(
        record.get("measurement_type") == "measured_whole_device"
        and _finite_value(record.get("energy_kwh")) is not None
        for record in energy_records
    )
    estimated_count = sum(
        record.get("measurement_type") == "estimated_whole_device"
        and _finite_value(record.get("energy_kwh")) is not None
        for record in energy_records
    )
    has_whole_device_energy = measured_count + estimated_count > 0

    departments: dict[str, dict[str, float]] = defaultdict(
        lambda: {"measured_whole_device_kwh": 0.0, "estimated_whole_device_kwh": 0.0}
    )
    for record in energy_records:
        department = str(record.get("department") or "").strip()
        scope = record.get("measurement_type")
        value = _finite_value(record.get("energy_kwh"))
        if department and value is not None and scope in {
            "measured_whole_device",
            "estimated_whole_device",
        }:
            departments[department][f"{scope}_kwh"] += value

    daily_energy = [
        {
            "date": row["date"],
            "measured_whole_device_kwh": row["measured_whole_device_kwh"],
            "estimated_whole_device_kwh": row["estimated_whole_device_kwh"],
        }
        for row in energy["daily"]
        if row["measured_whole_device_kwh"] or row["estimated_whole_device_kwh"]
    ]
    data_available = bool(energy_records)

    return {
        "demo": False,
        "data_source": "Organization records" if data_available else "No imported or monitored energy records yet",
        "kpis": {
            "energy_kwh": energy["whole_device_energy_kwh"] if has_whole_device_energy else None,
            "measured_energy_kwh": (
                energy["measured_whole_device_kwh"] if measured_count else None
            ),
            "estimated_energy_kwh": (
                energy["estimated_whole_device_kwh"] if estimated_count else None
            ),
            "carbon_kg": None,
            "devices": device_count,
            "anomalies": investigation_count,
            "potential_savings_kwh": (
                sum(quantified_energy)
                if recommendations_complete and quantified_energy
                else None
            ),
            "potential_carbon_savings_kg": (
                sum(quantified_carbon)
                if recommendations_complete and quantified_carbon
                else None
            ),
            "green_score": None,
        },
        "energy_trend": daily_energy,
        "carbon_trend": [],
        "devices": energy["devices"],
        "applications": applications["applications"],
        "departments": [
            {"name": name, **values}
            for name, values in sorted(departments.items(), key=lambda item: item[0].casefold())
        ],
        "findings": _public_records(
            recent_findings,
            {"_id", "organization_id", "fingerprint"},
        ),
        "recommendations": _public_records(recommendation_records[:5], {
            "_id", "organization_id", "recommendation_key", "created_by",
        }),
        "calculation_notes": {
            "carbon": "Select a reporting region and applicable emission factor to calculate carbon.",
            "savings": "Potential savings are shown only when active recommendation records include quantified estimates.",
            "green_score": "See the Green IT Score page for a data-backed score or its missing-data explanation.",
        },
    }
