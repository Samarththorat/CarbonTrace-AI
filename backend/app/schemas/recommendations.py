from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


RecommendationStatus = Literal[
    "accepted",
    "dismissed",
    "in_progress",
    "completed",
]


class RecommendationStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: RecommendationStatus
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("note")
    @classmethod
    def normalize_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None
