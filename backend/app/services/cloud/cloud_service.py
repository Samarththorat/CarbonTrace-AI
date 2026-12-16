from typing import Any

from .aws_provider import AWSProvider
from .azure_provider import AzureProvider
from .gcp_provider import GCPProvider


class CloudService:
    def __init__(self) -> None:
        self.providers = {
            "aws": AWSProvider(),
            "azure": AzureProvider(),
            "gcp": GCPProvider(),
        }

    def statuses(self) -> list[dict[str, Any]]:
        return [provider.status() for provider in self.providers.values()]

    def status(self, provider_name: str) -> dict[str, Any] | None:
        provider = self.providers.get(provider_name.lower())
        return provider.status() if provider else None

    def resources(self, provider_name: str) -> list[dict[str, Any]] | None:
        provider = self.providers.get(provider_name.lower())
        if provider is None:
            return None
        return provider.discover_resources()
