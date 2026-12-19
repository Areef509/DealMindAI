
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


RationaleVerification = Literal[
    "user_reported_unverified",
    "not_provided",
]


class CrossDealLearningRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=3, max_length=2000)


class CrossDealLearningEvidence(BaseModel):
    outcome_id: UUID
    memory_id: str
    outcome: Literal["won", "lost", "stalled"]
    outcome_at: datetime
    rationale_verification: RationaleVerification
    proof_count: int | None = None


class CrossDealLearningResponse(BaseModel):
    opportunity_id: UUID
    origin: Literal["real", "synthetic"]
    query: str
    eligible_outcome_count: int
    retrieved_evidence_count: int
    matched_observation_count: int
    source_facts_truncated: bool
    evidence: list[CrossDealLearningEvidence]
