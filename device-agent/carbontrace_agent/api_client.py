"""HTTP client for the CarbonTrace agent endpoints."""

import json
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen


class AgentApiClient:
    def __init__(self, base_url: str, timeout_seconds: float = 10) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def _post(
        self, path: str, payload: dict[str, Any], headers: dict[str, str]
    ) -> dict[str, Any]:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        request = Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        with urlopen(request, timeout=self.timeout_seconds) as response:
            response_body = response.read()
        result = json.loads(response_body.decode("utf-8")) if response_body else {}
        if not isinstance(result, dict):
            raise ValueError("API response must be a JSON object")
        return result

    def register(
        self, payload: dict[str, str], enrollment_jwt: str
    ) -> dict[str, Any]:
        response = self._post(
            "/api/agent/register",
            payload,
            {"Authorization": f"Bearer {enrollment_jwt}"},
        )
        if not response.get("device_id") or not response.get("agent_token"):
            raise ValueError("Registration response is missing device credentials")
        return response

    def send_telemetry(
        self, payload: dict[str, Any], agent_token: str
    ) -> dict[str, Any]:
        return self._post(
            "/api/agent/telemetry",
            payload,
            {"X-Agent-Token": agent_token},
        )


def is_retryable_error(error: Exception) -> bool:
    if isinstance(error, HTTPError):
        return error.code == 429 or error.code >= 500
    from urllib.error import URLError

    return isinstance(error, (URLError, TimeoutError, OSError))
