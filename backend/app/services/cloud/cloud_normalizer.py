from typing import Any


def normalize_resource(
    provider: str,
    resource_id: str,
    name: str,
    resource_type: str,
    region: str | None = None,
) -> dict[str, Any]:
    return {
        "provider": provider,
        "resource_id": resource_id,
        "name": name,
        "resource_type": resource_type,
        "region": region,
        "utilization": None,
        "measurement_scope": "not_configured",
        "energy_kwh": None,
        "carbon_kgco2e": None,
    }
