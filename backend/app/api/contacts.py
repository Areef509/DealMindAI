
import structlog

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import CurrentUser, get_current_user
from backend.app.models.crm import Account, AuditLog, Contact
from backend.app.schemas.contacts import ContactCreate, ContactResponse


router = APIRouter(prefix="/contacts", tags=["Contacts"])
logger = structlog.get_logger(__name__)


@router.post(
    "",
    response_model=ContactResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_contact(
    payload: ContactCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContactResponse:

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

    contact = Contact(
        tenant_id=current_user.tenant_id,
        account_id=account.id,
        full_name=payload.full_name,
        email=str(payload.email) if payload.email else None,
        job_title=payload.job_title,
    )

    try:
        db.add(contact)
        db.flush()

        audit = AuditLog(
            tenant_id=current_user.tenant_id,
            actor_user_id=current_user.id,
            action="contact.created",
            resource_type="contact",
            resource_id=str(contact.id),
            details={
                "full_name": contact.full_name,
                "account_id": str(contact.account_id),
                "job_title": contact.job_title,
            },
        )

        db.add(audit)
        db.commit()

    except IntegrityError:
        db.rollback()
        logger.warning(
            "contact_creation_conflict",
            tenant_id=str(current_user.tenant_id),
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Contact creation conflict. Verify the account and contact data.",
        )

    except Exception:
        db.rollback()
        logger.exception(
            "contact_creation_failed",
            tenant_id=str(current_user.tenant_id),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Contact creation failed.",
        )

    logger.info(
        "contact_created",
        contact_id=str(contact.id),
        tenant_id=str(current_user.tenant_id),
    )

    return ContactResponse.model_validate(contact)


@router.get(
    "",
    response_model=list[ContactResponse],
)
def list_contacts(
    account_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ContactResponse]:

    statement = select(Contact).where(
        Contact.tenant_id == current_user.tenant_id
    )

    if account_id:
        from uuid import UUID

        try:
            parsed_account_id = UUID(account_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid account ID.",
            )

        statement = statement.where(
            Contact.account_id == parsed_account_id
        )

    statement = (
        statement
        .order_by(Contact.created_at.desc())
        .limit(limit)
        .offset(offset)
    )

    contacts = db.scalars(statement).all()

    return [
        ContactResponse.model_validate(contact)
        for contact in contacts
    ]
