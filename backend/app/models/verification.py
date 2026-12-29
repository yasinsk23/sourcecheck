"""Review, permission decision and receipt models."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import EvidenceStatus, ReviewStatus, VerificationState
from app.models.base import Base, CreatedAt, JSONType, Timestamps, UUIDPrimaryKey


class VerificationReview(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "verification_reviews"
    __table_args__ = (Index("ix_verification_reviews_source", "source_id", "created_at"),)

    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    source_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source_versions.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=ReviewStatus.PENDING)
    outcome: Mapped[str | None] = mapped_column(String(30))
    reason: Mapped[str | None] = mapped_column(Text)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    review_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PermissionDecision(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "permission_decisions"
    __table_args__ = (Index("ix_permission_decisions_source", "source_id", "created_at"),)

    review_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("verification_reviews.id", ondelete="SET NULL")
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    source_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source_versions.id", ondelete="SET NULL")
    )
    dimension: Mapped[str] = mapped_column(String(40), nullable=False)
    state: Mapped[str] = mapped_column(String(30), nullable=False)
    intended_use: Mapped[str | None] = mapped_column(Text)
    conditions_json: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    evidence_refs: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    rationale: Mapped[str | None] = mapped_column(Text)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    policy_version: Mapped[str] = mapped_column(String(40), nullable=False, default="unset")


class Receipt(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "receipts"

    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("receipt_versions.id", ondelete="SET NULL", use_alter=True)
    )


class ReceiptVersion(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "receipt_versions"
    __table_args__ = (UniqueConstraint("receipt_id", "version", name="uq_receipt_version"),)

    receipt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("receipts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0")
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)
    operational_status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    payload_json: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    signature: Mapped[str | None] = mapped_column(String(200))
    signing_key_id: Mapped[str | None] = mapped_column(String(80))
    issued_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReviewStateMarker:
    """Not a model; documents the review lifecycle states used by services."""

    ALLOWED_VERIFICATION_STATES = tuple(state.value for state in VerificationState)
    ALLOWED_EVIDENCE_STATES = tuple(state.value for state in EvidenceStatus)
