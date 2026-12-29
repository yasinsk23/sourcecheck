"""Pydantic schemas for human review and permission decisions."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import EvidenceStatus, PermissionDimension, PermissionState, ReviewOutcome
from app.schemas.sources import SourceOut


class DimensionDecisionIn(BaseModel):
    dimension: PermissionDimension
    state: PermissionState
    conditions: list[str] = Field(default_factory=list, max_length=20)
    evidence_refs: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class ReviewRequest(BaseModel):
    outcome: ReviewOutcome
    rationale: str = Field(min_length=5, max_length=4000)
    expires_at: datetime | None = None
    decisions: list[DimensionDecisionIn] = Field(default_factory=list, max_length=20)
    evidence_refs: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID
    source_version_id: uuid.UUID | None
    status: str
    outcome: str | None
    reason: str | None
    reviewer_id: uuid.UUID | None
    assigned_to: uuid.UUID | None
    review_expires_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    review_id: uuid.UUID | None
    source_id: uuid.UUID
    source_version_id: uuid.UUID | None
    dimension: str
    state: str
    intended_use: str | None
    conditions: list[str] = Field(validation_alias="conditions_json")
    evidence_refs: list[str]
    rationale: str | None
    reviewer_id: uuid.UUID | None
    decided_at: datetime | None
    expires_at: datetime | None
    policy_version: str
    created_at: datetime


class VerificationDetailOut(BaseModel):
    source: SourceOut
    verification_state: str
    verdict: str | None
    latest_review: ReviewOut | None
    decisions: list[DecisionOut]
    decision_expired: bool


class VerificationHistoryOut(BaseModel):
    source_id: uuid.UUID
    reviews: list[ReviewOut]
    decisions: list[DecisionOut]


class EvidenceReviewRequest(BaseModel):
    status: EvidenceStatus
    notes: str = Field(min_length=3, max_length=4000)
