
import structlog

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import CurrentUser, get_current_user
from backend.app.models.crm import (
    AuditLog,
    DealOutcome,
    Interaction,
    Opportunity,
)
from backend.app.schemas.deal_outcomes import (
    DealOutcomeCreate,
    DealOutcomeResponse,
)


logger = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/opportunities",
    tags=["Deal Outcomes"],
)


def set_tenant_context(db: Session, tenant_id: UUID) -> None:
    db.execute(
        text(
            "SELECT set_config("
            "'app.current_tenant_id', :tenant_id, true)"
        ),
        {"tenant_id": str(tenant_id)},
    )


@router.post(
    "/{opportunity_id}/outcome",
    response_model=DealOutcomeResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_deal_outcome(
    opportunity_id: UUID,
    payload: DealOutcomeCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> DealOutcomeResponse:
    """
    Record one manually reported outcome per opportunity.

    A manual outcome must have a source interaction and a supplied
    rationale. Its origin must match the opportunity's learning origin.

    Outcome and audit record are committed atomically.
    Hindsight synchronization is a separate workflow.
    """

    try:
        set_tenant_context(db, current_user.tenant_id)

        # Lock the opportunity to serialize concurrent outcome creation.
        opportunity = db.execute(
            select(Opportunity)
            .where(
                Opportunity.id == opportunity_id,
                Opportunity.tenant_id == current_user.tenant_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if opportunity is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Opportunity not found.",
            )

        # Prevent real/synthetic learning-origin contamination.
        if payload.origin != opportunity.learning_origin:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Outcome origin must match the opportunity's "
                    "learning origin."
                ),
            )

        source_interaction = db.execute(
            select(Interaction).where(
                Interaction.id == payload.source_interaction_id,
                Interaction.opportunity_id == opportunity_id,
                Interaction.tenant_id == current_user.tenant_id,
            )
        ).scalar_one_or_none()

        if source_interaction is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "The source interaction does not belong "
                    "to this opportunity or tenant."
                ),
            )

        existing_outcome = db.execute(
            select(DealOutcome).where(
                DealOutcome.tenant_id == current_user.tenant_id,
                DealOutcome.opportunity_id == opportunity_id,
            )
        ).scalar_one_or_none()

        if existing_outcome is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "An outcome has already been recorded "
                    "for this opportunity."
                ),
            )

        outcome_record = DealOutcome(
            tenant_id=current_user.tenant_id,
            opportunity_id=opportunity_id,
            source_interaction_id=payload.source_interaction_id,
            recorded_by=current_user.id,
            outcome=payload.outcome,
            origin=payload.origin,
            reason=payload.reason,
            rationale_verification="user_reported_unverified",
            source_type="manual",
            source_dataset=None,
            source_record_id=None,
            outcome_at=payload.outcome_at,
        )

        db.add(outcome_record)
        db.flush()

        audit_record = AuditLog(
            tenant_id=current_user.tenant_id,
            actor_user_id=current_user.id,
            action="deal_outcome.created",
            resource_type="deal_outcome",
            resource_id=str(outcome_record.id),
            details={
                "opportunity_id": str(opportunity_id),
                "source_interaction_id": str(
                    payload.source_interaction_id
                ),
                "outcome": payload.outcome,
                "origin": payload.origin,
                "source_type": "manual",
                "rationale_verification": "user_reported_unverified",
                "outcome_at": payload.outcome_at.isoformat(),
            },
        )

        db.add(audit_record)
        db.flush()

        response = DealOutcomeResponse.model_validate(outcome_record)

        db.commit()

        logger.info(
            "deal_outcome_created",
            opportunity_id=str(opportunity_id),
            outcome_id=str(outcome_record.id),
            outcome=payload.outcome,
            origin=payload.origin,
            source_type="manual",
            tenant_id=str(current_user.tenant_id),
        )

        return response

    except HTTPException:
        db.rollback()
        raise

    except IntegrityError:
        db.rollback()

        logger.warning(
            "deal_outcome_integrity_conflict",
            opportunity_id=str(opportunity_id),
            tenant_id=str(current_user.tenant_id),
        )

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "An outcome could not be created because "
                "of a database constraint conflict."
            ),
        )

    except Exception:
        db.rollback()

        logger.exception(
            "deal_outcome_creation_failed",
            opportunity_id=str(opportunity_id),
            tenant_id=str(current_user.tenant_id),
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create deal outcome.",
        )
