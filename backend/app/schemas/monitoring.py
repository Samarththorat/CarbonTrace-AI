from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DeviceRegistrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(min_length=8, max_length=128)
    hostname: str = Field(min_length=1, max_length=255)
    operating_system: str = Field(min_length=1, max_length=120)
    agent_version: str = Field(min_length=1, max_length=40)


class ProcessSample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    cpu_percent: float = Field(ge=0, le=100)
    memory_percent: float = Field(ge=0, le=100)


class TelemetryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(min_length=8, max_length=128)
    timestamp: datetime
    cpu_utilization_percent: float | None = Field(default=None, ge=0, le=100)
    memory_utilization_percent: float | None = Field(default=None, ge=0, le=100)
    gpu_utilization_percent: float | None = Field(default=None, ge=0, le=100)
    uptime_seconds: float = Field(ge=0)
    idle_seconds: float | None = Field(default=None, ge=0)
    battery_percent: float | None = Field(default=None, ge=0, le=100)
    power_source: Literal["ac", "battery", "unknown", "unavailable"]
    cpu_energy_joules: float | None = Field(default=None, ge=0)
    measurement_type: Literal["measured_cpu_package", "unavailable"]
    processes: list[ProcessSample] = Field(default_factory=list, max_length=50)
