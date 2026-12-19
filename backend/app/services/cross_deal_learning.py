
from __future__ import annotations

from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.crm import DealOutcome, DealOutcomeMemorySync
from backend.app.schemas.cross_deal_learning import (
    CrossDealLearningEvidence,
    CrossDealLearningResponse,
)
from backend.app.services.hindsight_memory import get_hindsight_client


logger = structlog.get_logger(__name__)

MAX_RECALL_TOKENS = 2048
MAX_SOURCE_FACT_TOKENS = 2048

ALLOWED_RATIONALE_VERIFICATION = {
    "user_reported_unverified",
    "not_provided",
}


def build_outcome_bank_id(tenant_id: UUID, origin: str) -> str:
    if origin not in {"real", "synthetic"}:
        raise ValueError("Unsupported outcome origin.")

    return f"tenant-{origin}-{tenant_id.hex}"


def get_eligible_outcomes(
    db: Session,
    tenant_id: UUID,
    opportunity_id: UUID,
    origin: str,
) -> dict[str, DealOutcome]:
    """Return completed, retained outcomes from other opportunities."""

    expected_bank_id = build_outcome_bank_id(tenant_id, origin)

    rows = db.execute(
        select(DealOutcome, DealOutcomeMemorySync)
        .join(
            DealOutcomeMemorySync,
            (DealOutcomeMemorySync.tenant_id == DealOutcome.tenant_id)
            & (DealOutcomeMemorySync.outcome_id == DealOutcome.id),
        )
        .where(
            DealOutcome.tenant_id == tenant_id,
            DealOutcome.origin == origin,
            DealOutcome.opportunity_id != opportunity_id,
            DealOutcomeMemorySync.tenant_id == tenant_id,
            DealOutcomeMemorySync.status == "completed",
            DealOutcomeMemorySync.bank_id == expected_bank_id,
            DealOutcomeMemorySync.submitted_memory_count > 0,
            DealOutcomeMemorySync.retained_memory_count > 0,
            DealOutcomeMemorySync.synced_at.is_not(None),
        )
    ).all()

    return {
        str(outcome.id): outcome
        for outcome, _sync in rows
    }


async def retrieve_cross_deal_evidence(
    *,
    db: Session,
    tenant_id: UUID,
    opportunity_id: UUID,
    origin: str,
    query: str,
) -> CrossDealLearningResponse:
    """
    Retrieve outcome memories and validate their source facts against
    completed tenant-scoped database sync records.

    Raw Hindsight text and unverified rationales are never returned.
    """

    if origin not in {"real", "synthetic"}:
        raise ValueError("Unsupported outcome origin.")

    if not isinstance(query, str) or len(query.strip()) < 3:
        raise ValueError("A meaningful cross-deal query is required.")

    normalized_query = query.strip()

    eligible_outcomes = get_eligible_outcomes(
        db=db,
        tenant_id=tenant_id,
        opportunity_id=opportunity_id,
        origin=origin,
    )

    if not eligible_outcomes:
        return CrossDealLearningResponse(
            opportunity_id=opportunity_id,
            origin=origin,
            query=normalized_query,
            eligible_outcome_count=0,
            retrieved_evidence_count=0,
            matched_observation_count=0,
            source_facts_truncated=False,
            evidence=[],
        )

    bank_id = build_outcome_bank_id(tenant_id, origin)
    client = get_hindsight_client()

    try:
        response = await client.arecall(
            bank_id=bank_id,
            query=normalized_query,
            max_tokens=MAX_RECALL_TOKENS,
            budget="mid",
            trace=False,
            include_source_facts=True,
            max_source_facts_tokens=MAX_SOURCE_FACT_TOKENS,
        )

        raw_source_facts = (
            list(response.source_facts.values())
            if response.source_facts
            else []
        )

        evidence: list[CrossDealLearningEvidence] = []
        accepted_memory_ids: set[str] = set()

        for fact in raw_source_facts:
            metadata = getattr(fact, "metadata", None)

            if not isinstance(metadata, dict):
                continue

            outcome_id = metadata.get("outcome_id")
            if not isinstance(outcome_id, str):
                continue

            outcome = eligible_outcomes.get(outcome_id)
            if outcome is None:
                continue

            if metadata.get("record_type") != "deal_outcome":
                continue

            if metadata.get("origin") != origin:
                continue

            rationale_verification = metadata.get(
                "rationale_verification"
            )

            if (
                rationale_verification
                not in ALLOWED_RATIONALE_VERIFICATION
            ):
                continue

            memory_id = getattr(fact, "id", None)

            if not isinstance(memory_id, str) or not memory_id:
                continue

            if memory_id in accepted_memory_ids:
                continue

            accepted_memory_ids.add(memory_id)

            evidence.append(
                CrossDealLearningEvidence(
                    outcome_id=outcome.id,
                    memory_id=memory_id,
                    outcome=outcome.outcome,
                    outcome_at=outcome.outcome_at,
                    rationale_verification=rationale_verification,
                    proof_count=getattr(fact, "proof_count", None),
                )
            )

        matched_observation_ids: set[str] = set()

        for result in response.results or []:
            source_fact_ids = getattr(result, "source_fact_ids", None)
            result_id = getattr(result, "id", None)

            if not isinstance(source_fact_ids, list) or not source_fact_ids:
                continue

            if not all(
                isinstance(source_id, str)
                and source_id in accepted_memory_ids
                for source_id in source_fact_ids
            ):
                continue

            if isinstance(result_id, str) and result_id:
                matched_observation_ids.add(result_id)

        logger.info(
            "cross_deal_learning_retrieved",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
            origin=origin,
            eligible_outcome_count=len(eligible_outcomes),
            retrieved_evidence_count=len(evidence),
            matched_observation_count=len(matched_observation_ids),
        )

        return CrossDealLearningResponse(
            opportunity_id=opportunity_id,
            origin=origin,
            query=normalized_query,
            eligible_outcome_count=len(eligible_outcomes),
            retrieved_evidence_count=len(evidence),
            matched_observation_count=len(matched_observation_ids),
            source_facts_truncated=(
                response.source_facts_truncated is True
            ),
            evidence=evidence,
        )

    finally:
        try:
            await client.aclose()
        except Exception:
            logger.warning(
                "cross_deal_learning_client_close_failed",
                tenant_id=str(tenant_id),
                opportunity_id=str(opportunity_id),
            )
