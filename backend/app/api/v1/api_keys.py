"""API key management routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_access
from app.db import get_db
from app.domain.enums import MembershipRole
from app.schemas.auth import ApiKeyCreatedResponse, ApiKeyCreateRequest, ApiKeyOut
from app.services import auth as auth_service

router = APIRouter(prefix="/api-keys", tags=["api-keys"])

_admin = require_access("admin", MembershipRole.ADMIN)


@router.post("", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_key(
    body: ApiKeyCreateRequest,
    ctx: AuthContext = Depends(_admin),
    db: Session = Depends(get_db),
) -> ApiKeyCreatedResponse:
    record, full_key = auth_service.create_api_key(
        db, organization_id=ctx.organization_id, actor_id=ctx.user_id, name=body.name, scopes=body.scopes  # type: ignore[arg-type]
    )
    db.commit()
    return ApiKeyCreatedResponse(api_key=full_key, record=ApiKeyOut.model_validate(record))


@router.get("", response_model=list[ApiKeyOut])
def list_keys(
    ctx: AuthContext = Depends(_admin), db: Session = Depends(get_db)
) -> list[ApiKeyOut]:
    return [
        ApiKeyOut.model_validate(record)
        for record in auth_service.list_api_keys(db, ctx.organization_id)
    ]


@router.delete("/{key_id}", response_model=ApiKeyOut)
def revoke_key(
    key_id: uuid.UUID,
    ctx: AuthContext = Depends(_admin),
    db: Session = Depends(get_db),
) -> ApiKeyOut:
    record = auth_service.revoke_api_key(
        db, organization_id=ctx.organization_id, actor_id=ctx.user_id, key_id=key_id  # type: ignore[arg-type]
    )
    db.commit()
    return ApiKeyOut.model_validate(record)
