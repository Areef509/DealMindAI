from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MemoryRecallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(
        min_length=3,
        max_length=2000,
        description="Question to retrieve historical opportunity memory.",
    )


class MemoryRecallItem(BaseModel):
    id: str
    text: str
    type: str | None = None
    entities: list[str] | None = None
    context: str | None = None
    occurred_start: str | None = None
    occurred_end: str | None = None
    mentioned_at: str | None = None
    document_id: str | None = None
    metadata: dict[str, str] | None = None
    chunk_id: str | None = None
    tags: list[str] | None = None
    source_fact_ids: list[str] | None = None
    proof_count: int | None = None


class MemoryRecallResponse(BaseModel):
    opportunity_id: UUID
    query: str
    result_count: int
    source_fact_count: int
    source_facts_truncated: bool
    results: list[MemoryRecallItem]
    source_facts: list[MemoryRecallItem]