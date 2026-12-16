import os
from typing import Any

from .base_provider import BaseCloudProvider


class AWSProvider(BaseCloudProvider):
    name = "aws"

    def status(self) -> dict[str, Any]:
        configured = bool(os.getenv("AWS_ACCESS_KEY_ID") and os.getenv("AWS_SECRET_ACCESS_KEY"))
        return {
            "provider": self.name,
            "configured": configured,
            "status": "configured" if configured else "not_configured",
            "live_discovery": False,
            "limitations": ["SDK discovery is not implemented; live credentials are not used without an authorized SDK integration."],
        }

    def discover_resources(self) -> list[dict[str, Any]]:
        return []
