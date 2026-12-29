"""API dependencies: authentication context and authorization helpers."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core import security
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.db import get_db
from app.domain.enums import ROLE_RANK, MembershipRole
from app.models.identity import Membership
from app.services import auth as auth_service


@dataclass(frozen=True)
class AuthContext:
    organization_id: uuid.UUID
    user_id: uuid.UUID | None
    role: str | None
    scopes: frozenset[str]
    auth_type: str  # "jwt" | "api_key"
    api_key_id: uuid.UUID | None = None

    def has_role(self, min_role: MembershipRole) -> bool:
        if self.role is None:
            return False
        return ROLE_RANK.get(self.role, 0) >= ROLE_RANK[min_role]


def _bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise AuthenticationError("The Authorization header must use the Bearer scheme.")
    return parts[1].strip()


def get_auth_context(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
    x_organization_id: str | None = Header(default=None),
) -> AuthContext:
    if x_api_key:
        record = auth_service.authenticate_api_key(db, x_api_key)
        return AuthContext(
            organization_id=record.organization_id,
            user_id=None,
            role=None,
            scopes=frozenset(record.scopes or []),
            auth_type="api_key",
            api_key_id=record.id,
        )

    token = _bearer_token(authorization)
    if not token:
        raise AuthenticationError("Provide a Bearer access token or an X-API-Key header.")
    payload = security.decode_access_token(settings, token)
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except (ValueError, KeyError) as exc:
        raise AuthenticationError("The access token subject is not valid.") from exc

    organization_id: uuid.UUID | None = None
    if x_organization_id:
        try:
            organization_id = uuid.UUID(x_organization_id)
        except ValueError as exc:
            raise PermissionDeniedError("The X-Organization-Id header is not valid.") from exc
    elif payload.get("org"):
        try:
            organization_id = uuid.UUID(str(payload["org"]))
        except ValueError:
            organization_id = None

    membership = None
    if organization_id is not None:
        membership = db.execute(
            select(Membership).where(
                Membership.user_id == user_id, Membership.organization_id == organization_id
            )
        ).scalar_one_or_none()
    else:
        membership = auth_service.primary_membership(db, user_id)
    if membership is None:
        raise PermissionDeniedError("You are not a member of this organization.")
    return AuthContext(
        organization_id=membership.organization_id,
        user_id=user_id,
        role=membership.role,
        scopes=frozenset(),
        auth_type="jwt",
    )


def require_access(
    scope: str, min_role: MembershipRole = MembershipRole.MEMBER
) -> Callable[..., AuthContext]:
    """Authorize a JWT member by role, or an API key by scope."""

    def dependency(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if ctx.auth_type == "api_key":
            if scope not in ctx.scopes:
                raise PermissionDeniedError(f"The API key does not have the '{scope}' scope.")
            return ctx
        if not ctx.has_role(min_role):
            raise PermissionDeniedError(
                f"This action requires the organization role '{min_role.value}' or higher."
            )
        return ctx

    return dependency


def require_user(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
    if ctx.auth_type != "jwt" or ctx.user_id is None:
        raise PermissionDeniedError("This action requires a signed-in user, not an API key.")
    return ctx


def require_human_role(min_role: MembershipRole) -> Callable[..., AuthContext]:
    """Authorize a signed-in user with a minimum organization role.

    API keys are always rejected because actions such as review decisions
    require an accountable human reviewer.
    """

    def dependency(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if ctx.auth_type != "jwt" or ctx.user_id is None:
            raise PermissionDeniedError("This action requires a signed-in user, not an API key.")
        if not ctx.has_role(min_role):
            raise PermissionDeniedError(
                f"This action requires the organization role '{min_role.value}' or higher."
            )
        return ctx

    return dependency
