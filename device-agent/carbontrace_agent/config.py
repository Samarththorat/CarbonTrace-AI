"""Agent configuration and endpoint security validation."""

from dataclasses import dataclass
import os
from urllib.parse import urlsplit


def _positive_float(name: str, default: str) -> float:
    value = float(os.getenv(name, default))
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


def _positive_int(name: str, default: str) -> int:
    value = int(os.getenv(name, default))
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


def validate_api_base_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in ("https", "http") or not parsed.hostname:
        raise ValueError("API_BASE_URL must be an absolute HTTP(S) URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("API_BASE_URL must not contain credentials, query, or fragment")

    host = parsed.hostname.lower().rstrip(".")
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    is_local = host in local_hosts or host.endswith(".localhost")
    if parsed.scheme != "https" and not is_local:
        raise ValueError("HTTPS is required except for localhost development")
    return value.strip().rstrip("/")


@dataclass(frozen=True)
class AgentConfig:
    api_base_url: str
    interval_seconds: float = 60
    request_timeout_seconds: float = 10
    max_retries: int = 4
    retry_base_seconds: float = 1
    retry_max_seconds: float = 30
    max_processes: int = 10
    device_id: str | None = None
    agent_token: str | None = None
    enrollment_jwt: str | None = None
    agent_version: str = "1.0.0"
    queue_path: str = "./carbontrace-agent-queue.sqlite3"
    queue_max_records: int = 1000

    @classmethod
    def from_env(cls) -> "AgentConfig":
        api_base_url = os.getenv("API_BASE_URL", "").strip()
        if not api_base_url:
            raise ValueError("API_BASE_URL is required")
        retry_base = _positive_float("RETRY_BASE_SECONDS", "1")
        retry_max = _positive_float("RETRY_MAX_SECONDS", "30")
        if retry_max < retry_base:
            raise ValueError("RETRY_MAX_SECONDS must be at least RETRY_BASE_SECONDS")

        return cls(
            api_base_url=validate_api_base_url(api_base_url),
            interval_seconds=_positive_float("INTERVAL_SECONDS", "60"),
            request_timeout_seconds=_positive_float("REQUEST_TIMEOUT_SECONDS", "10"),
            max_retries=_positive_int("MAX_RETRIES", "4"),
            retry_base_seconds=retry_base,
            retry_max_seconds=retry_max,
            max_processes=_positive_int("MAX_PROCESSES", "10"),
            device_id=os.getenv("DEVICE_ID") or None,
            agent_token=os.getenv("AGENT_TOKEN") or None,
            enrollment_jwt=os.getenv("ENROLLMENT_JWT") or None,
            agent_version=os.getenv("AGENT_VERSION", "1.0.0"),
            queue_path=os.getenv("QUEUE_PATH", "./carbontrace-agent-queue.sqlite3"),
            queue_max_records=_positive_int("QUEUE_MAX_RECORDS", "1000"),
        )
