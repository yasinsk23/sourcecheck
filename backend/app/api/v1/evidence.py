"""Evidence review routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_human_role
from app.db import get_db
from app.domain.enums import MembershipRole
from app.schemas.sources import EvidenceOut
from app.schemas.verification import EvidenceReviewRequest
from app.services import verification as verification_service

router = APIRouter(prefix="/evidence", tags=["evidence"])

_review = require_human_role(MembershipRole.REVIEWER)


@router.post("/{evidence_id}/review", response_model=EvidenceOut)
def review_evidence(
    evidence_id: uuid.UUID,
    body: EvidenceReviewRequest,
    ctx: AuthContext = Depends(_review),
    db: Session = Depends(get_db),
) -> EvidenceOut:
    evidence = verification_service.review_evidence(
        db,
        organization_id=ctx.organization_id,
        evidence_id=evidence_id,
        actor_id=ctx.user_id,  # type: ignore[arg-type]
        status=body.status.value,
        notes=body.notes,
    )
    db.commit()
    return EvidenceOut.model_validate(evidence)
