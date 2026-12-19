from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


OutcomeMemorySyncStatus = Literal[
    "pending",
    "processing",
    "completed",
    "failed",
    "cancelled",
]


class OutcomeMemorySyncResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    outcome_id: UUID
    bank_id: str
    operation_id: str
    status: OutcomeMemorySyncStatus
    attempt_count: int = Field(ge=0)
    submitted_memory_count: int = Field(ge=0)
    retained_memory_count: int | None = Field(default=None, ge=0)
    last_error: str | None = None
    synced_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class OutcomeMemorySyncActionResponse(BaseModel):
    outcome_id: UUID
    operation_id: str
    bank_id: str
    status: OutcomeMemorySyncStatus
    accepted: bool
    completed: bool
    submitted_memory_count: int = Field(ge=0)
    retained_memory_count: int | None = Field(default=None, ge=0)
    attempt_count: int = Field(ge=0)
    message: str
