from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_current_user
from app.services.cloud.cloud_service import CloudService


router = APIRouter(prefix="/cloud", tags=["Cloud integrations"])
cloud_service = CloudService()


@router.get("/status")
async def cloud_status(user: dict = Depends(get_current_user)):
    return {
        "organization_id": user["organization_id"],
        "providers": cloud_service.statuses(),
        "live_discovery": False,
        "energy_measurements": "not_configured",
    }


@router.get("/{provider}/resources")
async def cloud_resources(
    provider: str,
    user: dict = Depends(get_current_user),
):
    status = cloud_service.status(provider)
    if status is None:
        raise HTTPException(status_code=404, detail="Unsupported cloud provider.")
    resources = cloud_service.resources(provider)
    return {
        "organization_id": user["organization_id"],
        "provider": status,
        "resources": resources or [],
    }
