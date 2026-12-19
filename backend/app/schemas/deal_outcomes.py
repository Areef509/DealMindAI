
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DealOutcomeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_interaction_id: UUID
    outcome: Literal["won", "lost", "stalled"]
    origin: Literal["real", "synthetic"]
    reason: str = Field(min_length=10, max_length=5000)
    outcome_at: datetime

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        value = value.strip()

        if len(value) < 10:
            raise ValueError(
                "Outcome reason must contain at least 10 characters."
            )

        return value

    @field_validator("outcome_at")
    @classmethod
    def validate_outcome_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(
                "Outcome timestamp must include a timezone."
            )

        return value.astimezone(timezone.utc)


class DealOutcomeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    opportunity_id: UUID
    source_interaction_id: UUID | None
    recorded_by: UUID
    outcome: Literal["won", "lost", "stalled"]
    origin: Literal["real", "synthetic"]
    reason: str | None
    rationale_verification: Literal[
        "user_reported_unverified",
        "not_provided",
    ]
    source_type: Literal["manual", "historical_import"]
    source_dataset: str | None
    source_record_id: str | None
    outcome_at: datetime
    created_at: datetime
    updated_at: datetime
