
from __future__ import annotations

from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from hindsight_client_api.exceptions import ApiException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import CurrentUser, get_current_user
from backend.app.models.crm import Opportunity
from backend.app.schemas.cross_deal_learning import (
    CrossDealLearningRequest,
    CrossDealLearningResponse,
)
from backend.app.services.cross_deal_learning import (
    retrieve_cross_deal_evidence,
)
from backend.app.services.hindsight_memory import HindsightConfigurationError


logger = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/opportunities",
    tags=["Cross-Deal Learning"],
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
    "/{opportunity_id}/cross-deal-learning",
    response_model=CrossDealLearningResponse,
)
async def retrieve_cross_deal_learning(
    opportunity_id: UUID,
    payload: CrossDealLearningRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CrossDealLearningResponse:

    tenant_id = current_user.tenant_id
    
    query = payload.query.strip()

    set_tenant_context(db, tenant_id)

    opportunity = db.execute(
        select(Opportunity).where(
            Opportunity.id == opportunity_id,
            Opportunity.tenant_id == tenant_id,
        )
    ).scalar_one_or_none()

    if opportunity is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Opportunity not found.",
        )

    try:
        return await retrieve_cross_deal_evidence(
            db=db,
            tenant_id=tenant_id,
            opportunity_id=opportunity_id,
            origin=opportunity.learning_origin,
            query=query,
        )

    except HindsightConfigurationError:
        logger.exception(
            "cross_deal_learning_configuration_failed",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hindsight memory service is not configured.",
        )

    except ApiException:
        logger.exception(
            "cross_deal_learning_provider_failed",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
            origin=opportunity.learning_origin,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Hindsight could not complete cross-deal retrieval.",
        )

    except HTTPException:
        raise

    except Exception:
        logger.exception(
            "cross_deal_learning_failed",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
            origin=opportunity.learning_origin,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve cross-deal learning evidence.",
        )

