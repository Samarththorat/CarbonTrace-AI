from abc import ABC, abstractmethod
from typing import Any


class CloudProviderError(Exception):
    pass


class BaseCloudProvider(ABC):
    name: str

    @abstractmethod
    def status(self) -> dict[str, Any]:
        """Return non-secret connection status."""

    @abstractmethod
    def discover_resources(self) -> list[dict[str, Any]]:
        """Discover resources or return an explicit not-configured status."""
