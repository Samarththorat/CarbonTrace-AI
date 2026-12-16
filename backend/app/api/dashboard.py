from fastapi import APIRouter, Depends

from app.api.dependencies import get_current_user


router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("", dependencies=[Depends(get_current_user)])
async def get_dashboard():
    return {
        "demo": True,
        "data_source": "Sample data - connect a source to replace these values",
        "kpis": {
            "energy_kwh": 3842.6,
            "carbon_kg": 1421.8,
            "devices": 48,
            "anomalies": 7,
            "potential_savings_kwh": 412.4,
            "green_score": 72,
        },
        "energy_trend": [
            {"month": "Jan", "kwh": 580}, {"month": "Feb", "kwh": 610},
            {"month": "Mar", "kwh": 595}, {"month": "Apr", "kwh": 635},
            {"month": "May", "kwh": 670}, {"month": "Jun", "kwh": 752},
        ],
        "carbon_trend": [
            {"month": "Jan", "kg": 214}, {"month": "Feb", "kg": 226},
            {"month": "Mar", "kg": 218}, {"month": "Apr", "kg": 231},
            {"month": "May", "kg": 251}, {"month": "Jun", "kg": 282},
        ],
        "devices": [
            {"name": "Servers", "kwh": 1680},
            {"name": "Laptops", "kwh": 924},
            {"name": "Desktops", "kwh": 711},
            {"name": "Cloud", "kwh": 527},
        ],
        "applications": [
            {"name": "Build services", "kwh": 860},
            {"name": "Virtualization", "kwh": 748},
            {"name": "CRM", "kwh": 490},
            {"name": "Analytics", "kwh": 420},
            {"name": "Collaboration", "kwh": 312},
        ],
        "departments": [
            {"name": "Engineering", "kwh": 1280},
            {"name": "Operations", "kwh": 920},
            {"name": "Sales", "kwh": 610},
            {"name": "Finance", "kwh": 410},
            {"name": "People", "kwh": 262},
        ],
        "findings": [
            {"title": "Sustained overnight server load", "severity": "High", "device": "SRV-PROD-04"},
            {"title": "Desktop idle-time cluster", "severity": "Medium", "device": "LON-DESK-18"},
        ],
        "recommendations": [
            {"title": "Schedule non-critical workloads", "priority": "High", "saving": "Approx. 180 kWh/month"},
            {"title": "Apply idle shutdown policy", "priority": "Medium", "saving": "Approx. 96 kWh/month"},
        ],
    }
