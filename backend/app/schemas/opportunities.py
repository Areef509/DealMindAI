
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


ALLOWED_STAGES = {
    "discovery",
    "qualification",
    "proposal",
    "negotiation",
    "closed_won",
    "closed_lost",
}


class OpportunityCreate(BaseModel):
    account_id: UUID
    name: str = Field(min_length=2, max_length=250)
    stage: str = "discovery"
    amount: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    currency: str = Field(default="USD", min_length=3, max_length=3)
    expected_close_date: datetime | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Opportunity name cannot be empty")
        return value

    @field_validator("stage")
    @classmethod
    def validate_stage(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in ALLOWED_STAGES:
            raise ValueError("Unsupported opportunity stage")
        return value

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        value = value.strip().upper()
        if len(value) != 3 or not value.isalpha():
            raise ValueError("Currency must be a three-letter code")
        return value


class OpportunityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    name: str
    stage: str
    amount: Decimal | None
    currency: str
    expected_close_date: datetime | None
    created_at: datetime
    learning_origin: Literal["real", "synthetic"]
