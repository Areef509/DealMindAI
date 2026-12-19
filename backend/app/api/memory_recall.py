from __future__ import annotations

from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from hindsight_client_api.exceptions import ApiException

from backend.app.core.database import get_db
from backend.app.core.dependencies import CurrentUser, get_current_user
from backend.app.models.crm import HindsightMemorySync, Opportunity
from backend.app.schemas.memory_recall import (
    MemoryRecallItem,
    MemoryRecallRequest,
    MemoryRecallResponse,
)
from backend.app.services.hindsight_memory import (
    HindsightConfigurationError,
    build_opportunity_bank_id,
    get_hindsight_client,
)


logger = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/opportunities",
    tags=["Hindsight Memory"],
)

MAX_RECALL_TOKENS = 2048
MAX_SOURCE_FACT_TOKENS = 2048


def set_tenant_context(
    db: Session,
    tenant_id: UUID,
) -> None:
    db.execute(
        text(
            "SELECT set_config("
            "'app.current_tenant_id', :tenant_id, true)"
        ),
        {"tenant_id": str(tenant_id)},
    )


def normalize_recall_item(item) -> MemoryRecallItem:
    return MemoryRecallItem(
        id=item.id,
        text=item.text,
        type=item.type,
        entities=item.entities,
        context=item.context,
        occurred_start=item.occurred_start,
        occurred_end=item.occurred_end,
        mentioned_at=item.mentioned_at,
        document_id=item.document_id,
        metadata=item.metadata,
        chunk_id=item.chunk_id,
        tags=item.tags,
        source_fact_ids=item.source_fact_ids,
        proof_count=item.proof_count,
    )


@router.post(
    "/{opportunity_id}/memory-recall",
    response_model=MemoryRecallResponse,
)
async def recall_opportunity_memory(
    opportunity_id: UUID,
    payload: MemoryRecallRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemoryRecallResponse:

    # 1. Establish the authenticated tenant context.
    set_tenant_context(db, current_user.tenant_id)

    # 2. Verify that this opportunity belongs to the authenticated tenant.
    opportunity = db.execute(
        select(Opportunity).where(
            Opportunity.id == opportunity_id,
            Opportunity.tenant_id == current_user.tenant_id,
        )
    ).scalar_one_or_none()

    if opportunity is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Opportunity not found.",
        )

    # 3. Require at least one confirmed memory retention.
    completed_sync = db.execute(
        select(HindsightMemorySync.id)
        .where(
            HindsightMemorySync.tenant_id == current_user.tenant_id,
            HindsightMemorySync.opportunity_id == opportunity_id,
            HindsightMemorySync.status == "completed",
        )
        .limit(1)
    ).scalar_one_or_none()

    if completed_sync is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No completed Hindsight memory sync exists for this opportunity.",
        )

    # 4. Derive the bank ID internally.
    bank_id = build_opportunity_bank_id(
        current_user.tenant_id,
        opportunity.id,
    )

    # 5. Create the configured Hindsight client.
    try:
        client = get_hindsight_client()

    except HindsightConfigurationError:
        logger.exception(
            "hindsight_recall_configuration_failed",
            tenant_id=str(current_user.tenant_id),
            opportunity_id=str(opportunity_id),
        )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hindsight memory service is not configured.",
        )

    try:
        # 6. Retrieve opportunity-specific historical memory.
        response = await client.arecall(
            bank_id=bank_id,
            query=payload.query.strip(),
            max_tokens=MAX_RECALL_TOKENS,
            budget="mid",
            trace=False,
            include_source_facts=True,
            max_source_facts_tokens=MAX_SOURCE_FACT_TOKENS,
        )

        results = [
            normalize_recall_item(item)
            for item in response.results
        ]

        source_fact_values = (
            list(response.source_facts.values())
            if response.source_facts
            else []
        )

        source_facts = [
            normalize_recall_item(item)
            for item in source_fact_values
        ]

        logger.info(
            "hindsight_memory_recalled",
            tenant_id=str(current_user.tenant_id),
            opportunity_id=str(opportunity_id),
            result_count=len(results),
            source_fact_count=len(source_facts),
        )

        return MemoryRecallResponse(
            opportunity_id=opportunity_id,
            query=payload.query.strip(),
            result_count=len(results),
            source_fact_count=len(source_facts),
            source_facts_truncated=(
                response.source_facts_truncated is True
            ),
            results=results,
            source_facts=source_facts,
        )

    except HTTPException:
        raise

    except ApiException as exc:
        provider_status = getattr(exc, "status", None)

        logger.exception(
            "hindsight_memory_recall_provider_failed",
            tenant_id=str(current_user.tenant_id),
            opportunity_id=str(opportunity_id),
            provider_status=provider_status,
        )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Hindsight could not complete the memory recall request.",
        )

    except Exception:
        logger.exception(
            "hindsight_memory_recall_failed",
            tenant_id=str(current_user.tenant_id),
            opportunity_id=str(opportunity_id),
        )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve opportunity memory.",
        )

    finally:
        try:
            await client.aclose()
        except Exception:
            logger.warning(
                "hindsight_client_close_failed",
                opportunity_id=str(opportunity_id),
            )