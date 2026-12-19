
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


MemorySyncStatus = Literal[
    "pending",
    "processing",
    "completed",
    "failed",
    "cancelled",
]


class MemorySyncResponse(BaseModel):
    """
    Public representation of a memory synchronization record.
    Does not expose credentials or provider payloads.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    interaction_id: UUID
    opportunity_id: UUID

    operation_id: str
    status: MemorySyncStatus

    attempt_count: int = Field(ge=0)
    submitted_evidence_count: int = Field(ge=0)

    retained_evidence_count: int | None = Field(
        default=None,
        ge=0,
    )

    last_error: str | None = None
    synced_at: datetime | None = None

    created_at: datetime
    updated_at: datetime


class MemorySyncActionResponse(BaseModel):
    """Response for submission, reconciliation, and retry actions."""

    interaction_id: UUID
    operation_id: str
    status: MemorySyncStatus

    accepted: bool
    completed: bool

    submitted_evidence_count: int = Field(ge=0)

    retained_evidence_count: int | None = Field(
        default=None,
        ge=0,
    )

    message: str


class MemorySyncRetryResponse(MemorySyncActionResponse):
    attempt_count: int = Field(ge=1)
