"""Human verification workflow: reviews, permission decisions and evidence review.

Rules enforced here:
- Only a human user with role reviewer or higher can submit a review or review
  evidence (the API layer enforces this; this service also receives ``actor_id``).
- A decision review must state all permission dimensions exactly once.
- A decision review must have a rationale and a future expiry.
- Every action writes an append-only audit event.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationError
from app.domain.enums import (
    AnalysisStatus,
    EvidenceStatus,
    PermissionDimension,
    PermissionState,
    ReviewOutcome,
    ReviewStatus,
    VerificationState,
    Verdict,
)
from app.models.evidence import Evidence
from app.models.sources import Source, SourceVersion
from app.models.verification import PermissionDecision, VerificationReview
from app.policy_engine.evaluator import DimensionAssessment, derive_verdict
from app.schemas.verification import ReviewRequest
from app.services import audit
from app.services.sources import get_source

# Outcome -> verdict for reviews that record a permission decision.
OUTCOME_VERDICTS: dict[ReviewOutcome, Verdict] = {
    ReviewOutcome.APPROVED: Verdict.VERIFIED,
    ReviewOutcome.CONDITIONAL_APPROVAL: Verdict.CONDITIONAL,
    ReviewOutcome.RESTRICTED: Verdict.RESTRICTED,
    ReviewOutcome.UNKNOWN: Verdict.UNKNOWN,
}
NO_DECISION_OUTCOMES = {ReviewOutcome.REJECTED, ReviewOutcome.EVIDENCE_REQUESTED}
ALL_DIMENSIONS: tuple[PermissionDimension, ...] = tuple(PermissionDimension)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


@dataclass(frozen=True)
class ReviewResult:
    review: VerificationReview
    decisions: list[PermissionDecision]
    source: Source


@dataclass(frozen=True)
class VerificationDetail:
    source: Source
    latest_review: VerificationReview | None
    decisions: list[PermissionDecision]
    decision_expired: bool


def _validate_evidence_refs(
    db: Session, source: Source, refs: set[uuid.UUID]
) -> None:
    if not refs:
        return
    found = set(
        db.execute(
            select(Evidence.id).where(Evidence.id.in_(refs), Evidence.source_id == source.id)
        )
        .scalars()
        .all()
    )
    missing = sorted(str(ref) for ref in refs - found)
    if missing:
        raise ValidationError(
            "Some evidence references do not belong to this source.",
            details={"missing_evidence_ids": missing},
        )


def _validate_decisions(
    request: ReviewRequest,
) -> tuple[dict[PermissionDimension, DimensionAssessment], dict[PermissionDimension, list[str]]]:
    seen: dict[PermissionDimension, DimensionAssessment] = {}
    conditions_by_dimension: dict[PermissionDimension, list[str]] = {}
    for item in request.decisions:
        if item.dimension in seen:
            raise ValidationError(
                f"Dimension '{item.dimension.value}' is provided more than once."
            )
        cleaned_conditions = [condition.strip() for condition in item.conditions if condition.strip()]
        if item.state == PermissionState.ALLOWED_WITH_CONDITIONS and not cleaned_conditions:
            raise ValidationError(
                f"Dimension '{item.dimension.value}' allows use with conditions, so at least one condition is required."
            )
        if item.state != PermissionState.ALLOWED_WITH_CONDITIONS and cleaned_conditions:
            raise ValidationError(
                f"Conditions are only valid for state 'allowed_with_conditions' (dimension '{item.dimension.value}')."
            )
        seen[item.dimension] = DimensionAssessment(
            item.dimension, item.state, tuple(cleaned_conditions)
        )
        conditions_by_dimension[item.dimension] = cleaned_conditions

    missing = [dim.value for dim in ALL_DIMENSIONS if dim not in seen]
    if missing:
        raise ValidationError(
            "Every permission dimension must have a decision.",
            details={"missing_dimensions": missing},
        )
    expected_verdict = derive_verdict(seen)
    expected_outcome = next(
        outcome for outcome, verdict in OUTCOME_VERDICTS.items() if verdict == expected_verdict
    )
    if request.outcome != expected_outcome:
        raise ValidationError(
            f"The outcome '{request.outcome.value}' does not match the dimension states. "
            f"The matching outcome is '{expected_outcome.value}'.",
            details={
                "expected_outcome": expected_outcome.value,
                "expected_verdict": expected_verdict.value,
            },
        )
    return seen, conditions_by_dimension


def submit_review(
    db: Session,
    *,
    organization_id: uuid.UUID,
    source_id: uuid.UUID,
    actor_id: uuid.UUID,
    request: ReviewRequest,
) -> ReviewResult:
    source = get_source(db, organization_id=organization_id, source_id=source_id)
    if source.analysis_status != AnalysisStatus.ANALYZED.value or source.current_version_id is None:
        raise ValidationError("The source must be analyzed before it can be reviewed.")
    if source.verification_state == VerificationState.UNVERIFIED.value:
        raise ValidationError("The source is not waiting for review.")

    rationale = request.rationale.strip()
    if len(rationale) < 5:
        raise ValidationError("A decision reason of at least 5 characters is required.")

    now = datetime.now(UTC)
    is_decision = request.outcome in OUTCOME_VERDICTS

    if is_decision:
        if request.expires_at is None:
            raise ValidationError("A decision review requires an expiry date.")
        expires_at = _aware(request.expires_at)
        if expires_at <= now:
            raise ValidationError("The decision expiry must be in the future.")
        dimensions, conditions_by_dimension = _validate_decisions(request)
    else:
        if request.decisions:
            raise ValidationError(
                f"Outcome '{request.outcome.value}' cannot include permission decisions."
            )
        if request.outcome not in NO_DECISION_OUTCOMES:
            raise ValidationError("The review outcome is not supported.")
        expires_at = _aware(request.expires_at) if request.expires_at is not None else None
        if expires_at is not None and expires_at <= now:
            raise ValidationError("The review expiry must be in the future.")
        dimensions = {}
        conditions_by_dimension = {}

    all_refs: set[uuid.UUID] = set(request.evidence_refs)
    for item in request.decisions:
        all_refs.update(item.evidence_refs)
    _validate_evidence_refs(db, source, all_refs)

    source_version = db.get(SourceVersion, source.current_version_id)
    assert source_version is not None

    previous_state = {
        "verification_state": source.verification_state,
        "verdict": source.verdict,
    }

    review = VerificationReview(
        source_id=source.id,
        source_version_id=source_version.id,
        status=ReviewStatus.COMPLETED.value,
        outcome=request.outcome.value,
        reason=rationale,
        reviewer_id=actor_id,
        assigned_to=actor_id,
        review_expires_at=expires_at,
        completed_at=now,
    )
    db.add(review)
    db.flush()

    decisions: list[PermissionDecision] = []
    if is_decision:
        verdict = OUTCOME_VERDICTS[request.outcome]
        evidence_map = {item.dimension: item.evidence_refs for item in request.decisions}
        for dimension in ALL_DIMENSIONS:
            decision = PermissionDecision(
                review_id=review.id,
                source_id=source.id,
                source_version_id=source_version.id,
                dimension=dimension.value,
                state=dimensions[dimension].state.value,
                intended_use=source.intended_use,
                conditions_json=conditions_by_dimension[dimension],
                evidence_refs=sorted(
                    {str(ref) for ref in request.evidence_refs}
                    | {str(ref) for ref in evidence_map.get(dimension, [])}
                ),
                rationale=rationale,
                reviewer_id=actor_id,
                decided_at=now,
                expires_at=expires_at,
                policy_version=source_version.metadata_json.get("preliminary", {})
                .get("preliminary_permission", {})
                .get("policy_version", "unset"),
            )
            db.add(decision)
            decisions.append(decision)
        source.verdict = verdict.value
        source.verification_state = VerificationState.DECIDED.value
    elif request.outcome == ReviewOutcome.EVIDENCE_REQUESTED:
        source.verification_state = VerificationState.PENDING_REVIEW.value
    else:  # rejected
        source.verdict = None
        source.verification_state = VerificationState.DECIDED.value
    db.flush()

    new_state = {
        "source_id": str(source.id),
        "source_version_id": str(source_version.id),
        "outcome": request.outcome.value,
        "verdict": source.verdict,
        "verification_state": source.verification_state,
        "decision_count": len(decisions),
        "expires_at": expires_at.isoformat() if expires_at else None,
    }
    audit.record_audit_event(
        db,
        action="review.completed",
        resource_type="verification_review",
        resource_id=str(review.id),
        actor_id=actor_id,
        organization_id=organization_id,
        previous_state=previous_state,
        new_state=new_state,
        reason=rationale,
    )
    audit.record_audit_event(
        db,
        action="source.verification_updated",
        resource_type="source",
        resource_id=str(source.id),
        actor_id=actor_id,
        organization_id=organization_id,
        previous_state=previous_state,
        new_state={
            "verification_state": source.verification_state,
            "verdict": source.verdict,
            "review_id": str(review.id),
            "outcome": request.outcome.value,
        },
        reason=rationale,
    )
    db.flush()
    return ReviewResult(review=review, decisions=decisions, source=source)


def _ordered(decisions: list[PermissionDecision]) -> list[PermissionDecision]:
    order = {dimension.value: index for index, dimension in enumerate(ALL_DIMENSIONS)}
    return sorted(decisions, key=lambda item: (order.get(item.dimension, 99), str(item.id)))


def get_verification(
    db: Session, *, organization_id: uuid.UUID, source_id: uuid.UUID
) -> VerificationDetail:
    source = get_source(db, organization_id=organization_id, source_id=source_id)
    latest_review = db.execute(
        select(VerificationReview)
        .where(VerificationReview.source_id == source.id)
        .order_by(VerificationReview.created_at.desc(), VerificationReview.id.desc())
        .limit(1)
    ).scalar_one_or_none()

    # Current permission decisions are the set from the newest review that recorded decisions.
    newest_decision = db.execute(
        select(PermissionDecision)
        .where(PermissionDecision.source_id == source.id)
        .order_by(PermissionDecision.created_at.desc(), PermissionDecision.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    decisions: list[PermissionDecision] = []
    if newest_decision is not None and newest_decision.review_id is not None:
        decisions = _ordered(
            list(
                db.execute(
                    select(PermissionDecision).where(
                        PermissionDecision.review_id == newest_decision.review_id
                    )
                ).scalars()
            )
        )
    expired = False
    if decisions and decisions[0].expires_at is not None:
        expired = _aware(decisions[0].expires_at) <= datetime.now(UTC)
    return VerificationDetail(
        source=source, latest_review=latest_review, decisions=decisions, decision_expired=expired
    )


def list_history(
    db: Session, *, organization_id: uuid.UUID, source_id: uuid.UUID
) -> tuple[list[VerificationReview], list[PermissionDecision]]:
    source = get_source(db, organization_id=organization_id, source_id=source_id)
    reviews = list(
        db.execute(
            select(VerificationReview)
            .where(VerificationReview.source_id == source.id)
            .order_by(VerificationReview.created_at.desc(), VerificationReview.id.desc())
        ).scalars()
    )
    stored_decisions = list(
        db.execute(
            select(PermissionDecision)
            .where(PermissionDecision.source_id == source.id)
            .order_by(PermissionDecision.created_at.desc(), PermissionDecision.id.desc())
        ).scalars()
    )
    # Group decisions under their review, newest review first, then by dimension.
    review_rank = {review.id: index for index, review in enumerate(reviews)}
    dimension_order = {dimension.value: index for index, dimension in enumerate(ALL_DIMENSIONS)}
    decisions = sorted(
        stored_decisions,
        key=lambda item: (
            review_rank.get(item.review_id, len(reviews)),
            dimension_order.get(item.dimension, 99),
            str(item.id),
        ),
    )
    return reviews, decisions


def review_evidence(
    db: Session,
    *,
    organization_id: uuid.UUID,
    evidence_id: uuid.UUID,
    actor_id: uuid.UUID,
    status: str,
    notes: str,
) -> Evidence:
    if status == EvidenceStatus.UNREVIEWED.value:
        raise ValidationError("Select accepted, rejected or disputed for an evidence review.")
    cleaned_notes = notes.strip()
    if len(cleaned_notes) < 3:
        raise ValidationError("Review notes are required.")
    evidence = db.get(Evidence, evidence_id)
    if evidence is None:
        raise NotFoundError("Evidence not found.")
    source = db.get(Source, evidence.source_id)
    if source is None or source.organization_id != organization_id or source.deleted_at is not None:
        raise NotFoundError("Evidence not found.")

    previous = {"status": evidence.status}
    evidence.status = status
    evidence.reviewed_by = actor_id
    evidence.reviewed_at = datetime.now(UTC)
    evidence.review_notes = cleaned_notes
    db.flush()
    audit.record_audit_event(
        db,
        action="evidence.reviewed",
        resource_type="evidence",
        resource_id=str(evidence.id),
        actor_id=actor_id,
        organization_id=organization_id,
        previous_state=previous,
        new_state={"status": evidence.status, "notes": cleaned_notes, "source_id": str(source.id)},
        reason=cleaned_notes,
    )
    db.flush()
    return evidence
