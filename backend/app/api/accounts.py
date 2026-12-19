
import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import CurrentUser, get_current_user
from backend.app.models.crm import Account, AuditLog
from backend.app.schemas.accounts import AccountCreate, AccountResponse


router = APIRouter(prefix="/accounts", tags=["Accounts"])
logger = structlog.get_logger(__name__)


@router.post(
    "",
    response_model=AccountResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_account(
    payload: AccountCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccountResponse:
    account = Account(
        tenant_id=current_user.tenant_id,
        name=payload.name,
        industry=payload.industry,
        website=payload.website,
    )

    try:
        db.add(account)
        db.flush()

        audit = AuditLog(
            tenant_id=current_user.tenant_id,
            actor_user_id=current_user.id,
            action="account.created",
            resource_type="account",
            resource_id=str(account.id),
            details={
                "name": account.name,
                "industry": account.industry,
            },
        )

        db.add(audit)
        db.commit()

    except IntegrityError:
        db.rollback()
        logger.warning(
            "account_creation_conflict",
            tenant_id=str(current_user.tenant_id),
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Account creation conflict. Check whether the account already exists.",
        )

    except Exception:
        db.rollback()
        logger.exception(
            "account_creation_failed",
            tenant_id=str(current_user.tenant_id),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Account creation failed.",
        )

    logger.info(
        "account_created",
        account_id=str(account.id),
        tenant_id=str(current_user.tenant_id),
    )

    return AccountResponse.model_validate(account)


@router.get(
    "",
    response_model=list[AccountResponse],
)
def list_accounts(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AccountResponse]:
    statement = (
        select(Account)
        .where(Account.tenant_id == current_user.tenant_id)
        .order_by(Account.created_at.desc())
        .limit(limit)
        .offset(offset)
    )

    accounts = db.scalars(statement).all()

    return [
        AccountResponse.model_validate(account)
        for account in accounts
    ]
