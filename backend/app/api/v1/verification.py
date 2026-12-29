"""Verification routes: pending review queue and human review workflow."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_access, require_human_role
from app.db import get_db
from app.domain.enums import MembershipRole
from app.schemas.sources import QueueResponse, SourceOut
from app.schemas.verification import (
    DecisionOut,
    ReviewOut,
    ReviewRequest,
    VerificationDetailOut,
    VerificationHistoryOut,
)
from app.services import sources as source_service
from app.services import verification as verification_service

router = APIRouter(prefix="/verification", tags=["verification"])

_read = require_access("verification:read", MembershipRole.MEMBER)
_review = require_human_role(MembershipRole.REVIEWER)


@router.get("/queue", response_model=QueueResponse)
def review_queue(
    limit: int = Query(default=25, ge=1, le=100),
    cursor: str | None = None,
    ctx: AuthContext = Depends(_read),
    db: Session = Depends(get_db),
) -> QueueResponse:
    page = source_service.list_queue(db, organization_id=ctx.organization_id, limit=limit, cursor=cursor)
    return QueueResponse(
        items=[SourceOut.model_validate(item) for item in page.items],
        next_cursor=page.next_cursor,
    )


@router.get("/{source_id}", response_model=VerificationDetailOut)
def get_verification(
    source_id: uuid.UUID,
    ctx: AuthContext = Depends(_read),
    db: Session = Depends(get_db),
) -> VerificationDetailOut:
    detail = verification_service.get_verification(
        db, organization_id=ctx.organization_id, source_id=source_id
    )
    return VerificationDetailOut(
        source=SourceOut.model_validate(detail.source),
        verification_state=detail.source.verification_state,
        verdict=detail.source.verdict,
        latest_review=ReviewOut.model_validate(detail.latest_review) if detail.latest_review else None,
        decisions=[DecisionOut.model_validate(item) for item in detail.decisions],
        decision_expired=detail.decision_expired,
    )


@router.get("/{source_id}/history", response_model=VerificationHistoryOut)
def get_verification_history(
    source_id: uuid.UUID,
    ctx: AuthContext = Depends(_read),
    db: Session = Depends(get_db),
) -> VerificationHistoryOut:
    reviews, decisions = verification_service.list_history(
        db, organization_id=ctx.organization_id, source_id=source_id
    )
    return VerificationHistoryOut(
        source_id=source_id,
        reviews=[ReviewOut.model_validate(item) for item in reviews],
        decisions=[DecisionOut.model_validate(item) for item in decisions],
    )


@router.post(
    "/{source_id}/review",
    response_model=VerificationDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def submit_review(
    source_id: uuid.UUID,
    body: ReviewRequest,
    ctx: AuthContext = Depends(_review),
    db: Session = Depends(get_db),
) -> VerificationDetailOut:
    verification_service.submit_review(
        db,
        organization_id=ctx.organization_id,
        source_id=source_id,
        actor_id=ctx.user_id,  # type: ignore[arg-type]
        request=body,
    )
    db.commit()
    detail = verification_service.get_verification(
        db, organization_id=ctx.organization_id, source_id=source_id
    )
    return VerificationDetailOut(
        source=SourceOut.model_validate(detail.source),
        verification_state=detail.source.verification_state,
        verdict=detail.source.verdict,
        latest_review=ReviewOut.model_validate(detail.latest_review) if detail.latest_review else None,
        decisions=[DecisionOut.model_validate(item) for item in detail.decisions],
        decision_expired=detail.decision_expired,
    )
