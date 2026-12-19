
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.core.security import (
    create_access_token,
    verify_password,
)
from backend.app.models.crm import Tenant, TenantMembership, User
from backend.app.schemas.auth import LoginRequest, LoginResponse
from backend.app.core.dependencies import CurrentUser, get_current_user

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)

settings = get_settings()


@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> LoginResponse:

    email = payload.email.strip().lower()

    # Set tenant context within the current transaction.
    # The third argument (true) makes this setting transaction-local.
    with db.begin():

        db.execute(
            text(
                "SELECT set_config("
                "'app.current_tenant_id', :tenant_id, true"
                ")"
            ),
            {
                "tenant_id": str(payload.tenant_id),
            },
        )

        # Find an active user visible within this tenant context.
        user = db.scalar(
            select(User).where(
                User.email == email,
                User.is_active.is_(True),
            )
        )

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email, password, or tenant",
            )

        # Verify that the user belongs to the requested tenant.
        membership = db.scalar(
            select(TenantMembership).where(
                TenantMembership.user_id == user.id,
                TenantMembership.tenant_id == payload.tenant_id,
            )
        )

        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email, password, or tenant",
            )

        # Verify that the tenant is active.
        tenant = db.scalar(
            select(Tenant).where(
                Tenant.id == payload.tenant_id,
                Tenant.is_active.is_(True),
            )
        )

        if tenant is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email, password, or tenant",
            )

        # Verify the submitted password against its stored hash.
        if not verify_password(
            payload.password,
            user.password_hash,
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email, password, or tenant",
            )

        # Preserve required values before transaction ends.
        user_id = user.id
        tenant_id = tenant.id
        role = membership.role

    # Issue the JWT after successful authentication.
    access_token = create_access_token(
        user_id=user_id,
        tenant_id=tenant_id,
    )

    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_minutes * 60,
        user_id=user_id,
        tenant_id=tenant_id,
        role=role,
    )



@router.get("/me")
def get_me(
    current_user: CurrentUser = Depends(get_current_user),
) -> dict:
    return {
        "user_id": str(current_user.id),
        "tenant_id": str(current_user.tenant_id),
        "email": current_user.email,
        "role": current_user.role,
    }
