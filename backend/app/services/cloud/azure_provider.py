import os
from typing import Any

from .base_provider import BaseCloudProvider


class AzureProvider(BaseCloudProvider):
    name = "azure"

    def status(self) -> dict[str, Any]:
        configured = bool(
            os.getenv("AZURE_TENANT_ID")
            and os.getenv("AZURE_CLIENT_ID")
            and os.getenv("AZURE_CLIENT_SECRET")
        )
        return {
            "provider": self.name,
            "configured": configured,
            "status": "configured" if configured else "not_configured",
            "live_discovery": False,
            "limitations": ["SDK discovery is not implemented; live credentials are not used without an authorized SDK integration."],
        }

    def discover_resources(self) -> list[dict[str, Any]]:
        return []
