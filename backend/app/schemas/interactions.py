
from datetime import datetime, timezone
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


ALLOWED_INTERACTION_TYPES = {
    "meeting",
    "call",
    "email",
    "demo",
    "note",
}


class InteractionCreate(BaseModel):
    opportunity_id: UUID
    interaction_type: str
    occurred_at: datetime
    source_reference: str | None = Field(
        default=None,
        max_length=1000,
    )
    transcript: str | None = Field(
        default=None,
        max_length=100000,
    )

    @field_validator("interaction_type")
    @classmethod
    def validate_interaction_type(cls, value: str) -> str:
        value = value.strip().lower()

        if value not in ALLOWED_INTERACTION_TYPES:
            raise ValueError("Unsupported interaction type")

        return value

    @field_validator("occurred_at")
    @classmethod
    def validate_occurred_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(
                "Interaction timestamp must include a timezone"
            )

        return value.astimezone(timezone.utc)

    @field_validator("source_reference")
    @classmethod
    def clean_source_reference(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        value = value.strip()
        return value or None

    @field_validator("transcript")
    @classmethod
    def clean_transcript(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        value = value.strip()
        return value or None


class InteractionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    opportunity_id: UUID
    interaction_type: str
    occurred_at: datetime
    source_reference: str | None
    transcript: str | None
    created_at: datetime
