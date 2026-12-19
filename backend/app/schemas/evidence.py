
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


ALLOWED_EVIDENCE_TYPES = {
    "requirement",
    "objection",
    "commitment",
    "stakeholder",
    "competitor",
    "budget",
    "timeline",
    "pain_point",
    "decision_criteria",
    "risk",
    "other",
}


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_type: str
    content: str = Field(min_length=3, max_length=5000)
    confidence: Decimal = Field(
        ge=0,
        le=1,
        max_digits=5,
        decimal_places=4,
    )
    source_start: int | None = Field(default=None, ge=0)
    source_end: int | None = Field(default=None, ge=0)
    evidence_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("evidence_type")
    @classmethod
    def validate_evidence_type(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in ALLOWED_EVIDENCE_TYPES:
            raise ValueError("Unsupported evidence type")
        return value

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Evidence content cannot be empty")
        return value

    @model_validator(mode="after")
    def validate_source_range(self):
        start = self.source_start
        end = self.source_end

        if (start is None) != (end is None):
            raise ValueError(
                "source_start and source_end must both be provided or both be null"
            )

        if start is not None and end is not None and end <= start:
            raise ValueError(
                "source_end must be greater than source_start"
            )

        return self


class EvidenceExtractionResponse(BaseModel):
    interaction_id: UUID
    evidence: list[EvidenceItem]
    extraction_model: str
    extracted_at: datetime


class EvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    interaction_id: UUID
    evidence_type: str
    content: str
    source_start: int | None
    source_end: int | None
    confidence: Decimal | None
    evidence_metadata: dict[str, Any] | None
    created_at: datetime
