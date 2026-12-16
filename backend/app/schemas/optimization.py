from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AssistantChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, min_length=8, max_length=80)
    region: str | None = Field(default=None, min_length=2, max_length=80)

    @model_validator(mode="after")
    def normalize_message(self):
        self.message = self.message.strip()
        if not self.message:
            raise ValueError("Message cannot be blank.")
        if self.region is not None:
            self.region = self.region.strip()
        return self


class SimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    energy_reduction_percent: float = Field(default=0, ge=0, le=100)
    active_device_count: int | None = Field(default=None, ge=1, le=1_000_000)
    baseline_operating_hours: float | None = Field(default=None, gt=0, le=744)
    scenario_operating_hours: float | None = Field(default=None, gt=0, le=744)
    device_id: str | None = Field(default=None, min_length=1, max_length=128)
    device_energy_kwh_override: float | None = Field(default=None, ge=0, le=1_000_000_000)
    region: str | None = Field(default=None, min_length=2, max_length=80)
    start: datetime | None = None
    end: datetime | None = None

    @model_validator(mode="after")
    def validate_paired_scenario_inputs(self):
        if (self.baseline_operating_hours is None) != (self.scenario_operating_hours is None):
            raise ValueError("Baseline and scenario operating hours must be supplied together.")
        if (self.device_id is None) != (self.device_energy_kwh_override is None):
            raise ValueError("Device ID and device energy override must be supplied together.")
        if self.region is not None:
            self.region = self.region.strip()
        return self


class SustainabilityReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: datetime | None = None
    end: datetime | None = None
    region: str | None = Field(default=None, min_length=2, max_length=80)

    @model_validator(mode="after")
    def normalize_period(self):
        if self.start and self.end and self.start > self.end:
            raise ValueError("Start time must be before end time.")
        if self.region is not None:
            self.region = self.region.strip()
        return self
