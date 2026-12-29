"""Authentication routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_user
from app.config import Settings, get_settings
from app.core.errors import AuthenticationError
from app.db import get_db
from app.models.identity import Organization
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    MeResponse,
    MembershipOut,
    OrganizationOut,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
    UserOut,
)
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RegisterResponse:
    user, org = auth_service.register_user(
        db,
        email=body.email,
        password=body.password,
        display_name=body.display_name,
        organization_name=body.organization_name,
    )
    membership = auth_service.primary_membership(db, user.id)
    assert membership is not None
    pair = auth_service.issue_token_pair(db, settings, user=user, membership=membership)
    db.commit()
    return RegisterResponse(
        **pair.__dict__,
        user=UserOut.model_validate(user),
        organization=OrganizationOut.model_validate(org),
    )


@router.post("/login", response_model=RegisterResponse)
def login(
    body: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RegisterResponse:
    user = auth_service.authenticate_user(db, email=body.email, password=body.password)
    membership = auth_service.primary_membership(db, user.id)
    if membership is None:
        raise AuthenticationError("The account has no organization membership.")
    pair = auth_service.issue_token_pair(db, settings, user=user, membership=membership)
    org = db.get(Organization, membership.organization_id)
    db.commit()
    return RegisterResponse(
        **pair.__dict__,
        user=UserOut.model_validate(user),
        organization=OrganizationOut.model_validate(org),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    body: RefreshRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    pair, _user = auth_service.rotate_refresh_token(db, settings, body.refresh_token)
    db.commit()
    return TokenResponse(**pair.__dict__)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(body: LogoutRequest, db: Session = Depends(get_db)) -> Response:
    auth_service.revoke_refresh_token(db, body.refresh_token)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeResponse)
def me(
    ctx: AuthContext = Depends(require_user), db: Session = Depends(get_db)
) -> MeResponse:
    from app.models.identity import User

    user = db.get(User, ctx.user_id)
    memberships = []
    for membership in auth_service.user_memberships(db, ctx.user_id):  # type: ignore[arg-type]
        org = db.get(Organization, membership.organization_id)
        if org is not None:
            memberships.append(MembershipOut(organization=OrganizationOut.model_validate(org), role=membership.role))
    assert user is not None
    return MeResponse(user=UserOut.model_validate(user), memberships=memberships)
