
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, EmailStr, field_validator


class ContactCreate(BaseModel):
    account_id: UUID
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr | None = None
    job_title: str | None = Field(default=None, max_length=150)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Contact name cannot be empty")
        return value

    @field_validator("job_title")
    @classmethod
    def clean_job_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class ContactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    full_name: str
    email: str | None
    job_title: str | None
    created_at: datetime
