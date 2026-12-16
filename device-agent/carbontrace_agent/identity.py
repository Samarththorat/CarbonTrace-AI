"""Non-secret device identity helpers."""

import platform
import uuid


def new_device_id() -> str:
    return str(uuid.uuid4())


def registration_payload(device_id: str, agent_version: str) -> dict[str, str]:
    return {
        "device_id": device_id,
        "hostname": platform.node(),
        "operating_system": platform.system(),
        "agent_version": agent_version,
    }
