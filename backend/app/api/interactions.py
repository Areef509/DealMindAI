
import structlog

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import CurrentUser, get_current_user
from backend.app.models.crm import AuditLog, Interaction, Opportunity
from backend.app.schemas.interactions import (
    InteractionCreate,
    InteractionResponse,
)


router = APIRouter(prefix="/interactions", tags=["Interactions"])
logger = structlog.get_logger(__name__)


@router.post(
    "",
    response_model=InteractionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_interaction(
    payload: InteractionCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InteractionResponse:

    opportunity = db.scalar(
        select(Opportunity).where(
            Opportunity.id == payload.opportunity_id,
            Opportunity.tenant_id == current_user.tenant_id,
        )
    )

    if opportunity is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Opportunity not found.",
        )

    interaction = Interaction(
        tenant_id=current_user.tenant_id,
        opportunity_id=opportunity.id,
        interaction_type=payload.interaction_type,
        occurred_at=payload.occurred_at,
        source_reference=payload.source_reference,
        transcript=payload.transcript,
    )

    try:
        db.add(interaction)
        db.flush()

        audit = AuditLog(
            tenant_id=current_user.tenant_id,
            actor_user_id=current_user.id,
            action="interaction.created",
            resource_type="interaction",
            resource_id=str(interaction.id),
            details={
                "opportunity_id": str(interaction.opportunity_id),
                "interaction_type": interaction.interaction_type,
                "occurred_at": interaction.occurred_at.isoformat(),
                "has_transcript": bool(interaction.transcript),
                "has_source_reference": bool(
                    interaction.source_reference
                ),
            },
        )

        db.add(audit)
        db.commit()

    except IntegrityError:
        db.rollback()
        logger.warning(
            "interaction_creation_conflict",
            tenant_id=str(current_user.tenant_id),
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Interaction creation conflict.",
        )

    except Exception:
        db.rollback()
        logger.exception(
            "interaction_creation_failed",
            tenant_id=str(current_user.tenant_id),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Interaction creation failed.",
        )

    logger.info(
        "interaction_created",
        interaction_id=str(interaction.id),
        opportunity_id=str(opportunity.id),
        tenant_id=str(current_user.tenant_id),
    )

    return InteractionResponse.model_validate(interaction)


@router.get(
    "",
    response_model=list[InteractionResponse],
)
def list_interactions(
    opportunity_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InteractionResponse]:

    opportunity = db.scalar(
        select(Opportunity).where(
            Opportunity.id == opportunity_id,
            Opportunity.tenant_id == current_user.tenant_id,
        )
    )

    if opportunity is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Opportunity not found.",
        )

    statement = (
        select(Interaction)
        .where(
            Interaction.tenant_id == current_user.tenant_id,
            Interaction.opportunity_id == opportunity_id,
        )
        .order_by(
            Interaction.occurred_at.desc(),
            Interaction.created_at.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    interactions = db.scalars(statement).all()

    return [
        InteractionResponse.model_validate(item)
        for item in interactions
    ]
