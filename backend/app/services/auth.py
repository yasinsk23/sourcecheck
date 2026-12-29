"""Registration, login, token rotation and API key services."""

from __future__ import annotations

import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core import security
from app.core.errors import AuthenticationError, ConflictError, NotFoundError, PermissionDeniedError, ValidationError
from app.domain.enums import MembershipRole
from app.models.identity import ApiKey, Membership, Organization, RefreshToken, User
from app.services import audit

API_KEY_SCOPES = {"sources:read", "sources:write", "verification:read", "evidence:read"}


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80]
    return slug or "org"


def _unique_slug(db: Session, name: str) -> str:
    base = _slugify(name)
    slug = base
    while db.execute(select(Organization.id).where(Organization.slug == slug)).first():
        slug = f"{base}-{secrets.token_hex(3)}"
    return slug


def register_user(
    db: Session,
    *,
    email: str,
    password: str,
    display_name: str,
    organization_name: str | None = None,
) -> tuple[User, Organization]:
    normalized_email = email.strip().lower()
    if db.execute(select(User.id).where(User.email == normalized_email)).first():
        raise ConflictError("An account with this email already exists.")
    if len(password) < security.MIN_PASSWORD_LENGTH:
        raise ValidationError(
            f"Password must be at least {security.MIN_PASSWORD_LENGTH} characters long."
        )
    user = User(
        email=normalized_email,
        password_hash=security.hash_password(password),
        display_name=display_name.strip(),
    )
    db.add(user)
    db.flush()
    org_name = (organization_name or f"{display_name.strip()}'s organization").strip() or "Organization"
    org = Organization(name=org_name, slug=_unique_slug(db, org_name))
    db.add(org)
    db.flush()
    db.add(Membership(user_id=user.id, organization_id=org.id, role=MembershipRole.OWNER.value))
    audit.record_audit_event(
        db,
        action="user.registered",
        resource_type="user",
        resource_id=str(user.id),
        actor_id=user.id,
        organization_id=org.id,
        new_state={"email": user.email, "organization_id": str(org.id)},
    )
    db.flush()
    return user, org


def authenticate_user(db: Session, *, email: str, password: str) -> User:
    user = db.execute(select(User).where(User.email == email.strip().lower())).scalar_one_or_none()
    if user is None or not security.verify_password(user.password_hash, password):
        raise AuthenticationError("The email or password is not correct.")
    if not user.is_active:
        raise AuthenticationError("This account is disabled.")
    user.last_login_at = datetime.now(UTC)
    return user


def primary_membership(db: Session, user_id: uuid.UUID) -> Membership | None:
    return db.execute(
        select(Membership)
        .where(Membership.user_id == user_id)
        .order_by(Membership.created_at.asc())
        .limit(1)
    ).scalar_one_or_none()


def user_memberships(db: Session, user_id: uuid.UUID) -> list[Membership]:
    return list(
        db.execute(
            select(Membership).where(Membership.user_id == user_id).order_by(Membership.created_at.asc())
        ).scalars()
    )


def issue_token_pair(db: Session, settings: Settings, *, user: User, membership: Membership) -> TokenPair:
    access_token, expires_in = security.create_access_token(
        settings, user_id=user.id, organization_id=membership.organization_id, role=membership.role
    )
    refresh_raw = security.generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=security.hash_token(refresh_raw),
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
        )
    )
    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_raw,
        token_type="bearer",
        expires_in=expires_in,
    )


def rotate_refresh_token(db: Session, settings: Settings, raw_token: str) -> tuple[TokenPair, User]:
    token_hash = security.hash_token(raw_token)
    record = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).scalar_one_or_none()
    if record is None:
        raise AuthenticationError("The refresh token is not valid.")
    now = datetime.now(UTC)
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if record.revoked_at is not None or expires_at <= now:
        raise AuthenticationError("The refresh token is expired or revoked.")
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("This account is disabled.")
    membership = primary_membership(db, user.id)
    if membership is None:
        raise AuthenticationError("The account has no organization membership.")

    new_pair = issue_token_pair(db, settings, user=user, membership=membership)
    db.flush()
    new_record = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == security.hash_token(new_pair.refresh_token))
    ).scalar_one()
    record.revoked_at = now
    record.replaced_by = new_record.id
    return new_pair, user


def revoke_refresh_token(db: Session, raw_token: str) -> None:
    record = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == security.hash_token(raw_token))
    ).scalar_one_or_none()
    if record is not None and record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)


# -- API keys -------------------------------------------------------------
def create_api_key(
    db: Session, *, organization_id: uuid.UUID, actor_id: uuid.UUID, name: str, scopes: list[str]
) -> tuple[ApiKey, str]:
    invalid = sorted(set(scopes) - API_KEY_SCOPES)
    if invalid:
        raise ValidationError(f"Unknown API key scopes: {', '.join(invalid)}.", details={"allowed": sorted(API_KEY_SCOPES)})
    if not scopes:
        raise ValidationError("At least one API key scope is required.")
    full_key, prefix = security.generate_api_key()
    record = ApiKey(
        organization_id=organization_id,
        created_by=actor_id,
        name=name.strip(),
        key_prefix=prefix,
        key_hash=security.hash_token(full_key),
        scopes=list(scopes),
        is_active=True,
    )
    db.add(record)
    db.flush()
    audit.record_audit_event(
        db,
        action="api_key.created",
        resource_type="api_key",
        resource_id=str(record.id),
        actor_id=actor_id,
        organization_id=organization_id,
        new_state={"name": record.name, "scopes": list(scopes), "key_prefix": prefix},
    )
    return record, full_key


def authenticate_api_key(db: Session, raw_key: str) -> ApiKey:
    prefix = security.parse_api_key_prefix(raw_key)
    if prefix is None:
        raise AuthenticationError("The API key is not valid.")
    candidates = db.execute(select(ApiKey).where(ApiKey.key_prefix == prefix)).scalars().all()
    key_hash = security.hash_token(raw_key)
    for record in candidates:
        if secrets.compare_digest(record.key_hash, key_hash):
            if not record.is_active or record.revoked_at is not None:
                raise AuthenticationError("The API key is revoked.")
            record.last_used_at = datetime.now(UTC)
            return record
    raise AuthenticationError("The API key is not valid.")


def list_api_keys(db: Session, organization_id: uuid.UUID) -> list[ApiKey]:
    return list(
        db.execute(
            select(ApiKey)
            .where(ApiKey.organization_id == organization_id)
            .order_by(ApiKey.created_at.desc())
        ).scalars()
    )


def revoke_api_key(
    db: Session, *, organization_id: uuid.UUID, actor_id: uuid.UUID, key_id: uuid.UUID
) -> ApiKey:
    record = db.get(ApiKey, key_id)
    if record is None or record.organization_id != organization_id:
        raise NotFoundError("API key not found.")
    if record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)
        record.is_active = False
        audit.record_audit_event(
            db,
            action="api_key.revoked",
            resource_type="api_key",
            resource_id=str(record.id),
            actor_id=actor_id,
            organization_id=organization_id,
            previous_state={"is_active": True},
            new_state={"is_active": False},
        )
    return record


def require_org_role(db: Session, user_id: uuid.UUID, organization_id: uuid.UUID, min_role: MembershipRole) -> Membership:
    from app.domain.enums import ROLE_RANK

    membership = db.execute(
        select(Membership).where(
            Membership.user_id == user_id, Membership.organization_id == organization_id
        )
    ).scalar_one_or_none()
    if membership is None or ROLE_RANK.get(membership.role, 0) < ROLE_RANK[min_role]:
        raise PermissionDeniedError("Your organization role does not allow this action.")
    return membership
