
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

class MemoryReflectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(
        min_length=3,
        max_length=2000,
        description="Business question to analyze using accumulated opportunity memory.",
    )


class ReflectedMemory(BaseModel):
    id: str | None = None
    text: str
    type: str | None = None
    context: str | None = None
    occurred_start: str | None = None
    occurred_end: str | None = None
    mentioned_at: str | None = None
    document_id: str | None = None
    chunk_id: str | None = None
    tags: list[str] | None = None
    metadata: dict[str, str] | None = None


class ReflectedMentalModel(BaseModel):
    id: str
    text: str
    context: str | None = None


class ReflectedDirective(BaseModel):
    id: str
    name: str
    content: str


class ReflectionUsage(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cached_tokens: int | None = None
    thoughts_tokens: int | None = None


class EvidenceValidationSummary(BaseModel):
    reference_count: int
    valid_reference_count: int
    invalid_reference_count: int
    items_without_evidence: int
    items_with_invalid_evidence: int
    
class ReflectedCrossDealEvidence(BaseModel):
    outcome_id: UUID
    memory_id: str
    outcome: Literal["won", "lost", "stalled"]
    outcome_at: datetime
    rationale_verification: Literal["user_reported_unverified"]
    proof_count: int | None = None

class MemoryReflectResponse(BaseModel):
    opportunity_id: UUID
    query: str
    reflection: str

    structured_output: dict | None = None
    structured_output_error: str | None = None

    memory_count: int
    memories: list[ReflectedMemory]

    mental_model_count: int
    mental_models: list[ReflectedMentalModel]

    directive_count: int
    directives: list[ReflectedDirective]
    learning_origin: Literal["real", "synthetic"]

    cross_deal_eligible_outcome_count: int
    cross_deal_retrieved_evidence_count: int
    cross_deal_matched_observation_count: int
    cross_deal_source_facts_truncated: bool
    cross_deal_evidence: list[ReflectedCrossDealEvidence]
    

    evidence_validation: EvidenceValidationSummary

    usage: ReflectionUsage | None = None
