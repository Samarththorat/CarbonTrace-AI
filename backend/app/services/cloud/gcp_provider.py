import os
from typing import Any

from .base_provider import BaseCloudProvider


class GCPProvider(BaseCloudProvider):
    name = "gcp"

    def status(self) -> dict[str, Any]:
        configured = bool(os.getenv("GOOGLE_APPLICATION_CREDENTIALS"))
        return {
            "provider": self.name,
            "configured": configured,
            "status": "configured" if configured else "not_configured",
            "live_discovery": False,
            "limitations": ["SDK discovery is not implemented; live credentials are not used without an authorized SDK integration."],
        }

    def discover_resources(self) -> list[dict[str, Any]]:
        return []
