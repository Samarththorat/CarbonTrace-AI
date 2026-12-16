from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


MeasurementType = Literal[
    "measured_whole_device",
    "estimated_whole_device",
    "measured_cpu_package",
    "unclassified",
]


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sheet_name: str | None = None
    limit: int = Field(default=10, ge=1, le=100)


class ValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sheet_name: str | None = None
    mapping: dict[str, str] | None = None
    measurement_type_default: MeasurementType = "unclassified"


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allow_partial: bool = False


class EmissionFactorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region: str = Field(min_length=2, max_length=80)
    grams_co2e_per_kwh: float = Field(gt=0, le=10000)
    source: str = Field(min_length=3, max_length=300)
    effective_from: datetime
    effective_to: datetime | None = None
    methodology: str = Field(min_length=3, max_length=300)
