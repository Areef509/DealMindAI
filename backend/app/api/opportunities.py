
import structlog

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import CurrentUser, get_current_user
from backend.app.models.crm import Account, AuditLog, Opportunity
from backend.app.schemas.opportunities import (
    ALLOWED_STAGES,
    OpportunityCreate,
    OpportunityResponse,
)


router = APIRouter(prefix="/opportunities", tags=["Opportunities"])
logger = structlog.get_logger(__name__)


@router.post(
    "",
    response_model=OpportunityResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_opportunity(
    payload: OpportunityCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OpportunityResponse:

    account = db.scalar(
        select(Account).where(
            Account.id == payload.account_id,
            Account.tenant_id == current_user.tenant_id,
        )
    )

    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found.",
        )

    opportunity = Opportunity(
        tenant_id=current_user.tenant_id,
        account_id=account.id,
        name=payload.name,
        stage=payload.stage,
        amount=payload.amount,
        currency=payload.currency,
        expected_close_date=payload.expected_close_date,
    )

    try:
        db.add(opportunity)
        db.flush()

        audit = AuditLog(
            tenant_id=current_user.tenant_id,
            actor_user_id=current_user.id,
            action="opportunity.created",
            resource_type="opportunity",
            resource_id=str(opportunity.id),
            details={
                "name": opportunity.name,
                "account_id": str(opportunity.account_id),
                "stage": opportunity.stage,
                "amount": (
                    str(opportunity.amount)
                    if opportunity.amount is not None
                    else None
                ),
                "currency": opportunity.currency,
            },
        )

        db.add(audit)
        db.commit()

    except IntegrityError:
        db.rollback()
        logger.warning(
            "opportunity_creation_conflict",
            tenant_id=str(current_user.tenant_id),
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Opportunity creation conflict.",
        )

    except Exception:
        db.rollback()
        logger.exception(
            "opportunity_creation_failed",
            tenant_id=str(current_user.tenant_id),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Opportunity creation failed.",
        )

    logger.info(
        "opportunity_created",
        opportunity_id=str(opportunity.id),
        tenant_id=str(current_user.tenant_id),
    )

    return OpportunityResponse.model_validate(opportunity)


@router.get(
    "",
    response_model=list[OpportunityResponse],
)
def list_opportunities(
    account_id: UUID | None = None,
    stage: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OpportunityResponse]:

    statement = select(Opportunity).where(
        Opportunity.tenant_id == current_user.tenant_id
    )

    if account_id is not None:
        statement = statement.where(
            Opportunity.account_id == account_id
        )

    if stage is not None:
        normalized_stage = stage.strip().lower()

        if normalized_stage not in ALLOWED_STAGES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Unsupported opportunity stage.",
            )

        statement = statement.where(
            Opportunity.stage == normalized_stage
        )

    statement = (
        statement
        .order_by(Opportunity.created_at.desc())
        .limit(limit)
        .offset(offset)
    )

    opportunities = db.scalars(statement).all()

    return [
        OpportunityResponse.model_validate(item)
        for item in opportunities
    ]
