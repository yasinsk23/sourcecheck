"""Source, version and monitoring models."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import (
    AnalysisStatus,
    FreshnessCheckStatus,
    OperationalStatus,
    SourceCategory,
    VerificationState,
)
from app.models.base import Base, CreatedAt, JSONType, Timestamps, UUIDPrimaryKey


class Source(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "sources"
    __table_args__ = (
        UniqueConstraint("organization_id", "canonical_id", name="uq_source_org_canonical"),
        Index("ix_sources_org_state", "organization_id", "verification_state"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    category: Mapped[str] = mapped_column(String(40), nullable=False, default=SourceCategory.GITHUB_REPOSITORY)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    canonical_id: Mapped[str] = mapped_column(String(300), nullable=False)
    name: Mapped[str | None] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    intended_use: Mapped[str | None] = mapped_column(Text)

    license_detected: Mapped[str | None] = mapped_column(String(64))
    license_detection_confidence: Mapped[float | None] = mapped_column(Float)

    analysis_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=AnalysisStatus.PENDING
    )
    analysis_error: Mapped[str | None] = mapped_column(Text)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    verification_state: Mapped[str] = mapped_column(
        String(32), nullable=False, default=VerificationState.UNVERIFIED
    )
    verdict: Mapped[str | None] = mapped_column(String(20))
    operational_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=OperationalStatus.ACTIVE
    )

    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source_versions.id", ondelete="SET NULL", use_alter=True)
    )

    monitoring_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    monitoring_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=1440)
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SourceVersion(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "source_versions"
    __table_args__ = (
        Index("ix_source_versions_source_fetched", "source_id", "fetched_at"),
    )

    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_label: Mapped[str] = mapped_column(String(120), nullable=False)
    commit_sha: Mapped[str | None] = mapped_column(String(64))
    default_branch: Mapped[str | None] = mapped_column(String(200))
    license_spdx: Mapped[str | None] = mapped_column(String(64))
    license_name: Mapped[str | None] = mapped_column(String(200))
    license_file_path: Mapped[str | None] = mapped_column(String(300))
    metadata_json: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    files_json: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class FreshnessCheck(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "freshness_checks"
    __table_args__ = (Index("ix_freshness_checks_source", "source_id", "created_at"),)

    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=FreshnessCheckStatus.PENDING)
    change_class: Mapped[str | None] = mapped_column(String(20))
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    details_json: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    error: Mapped[str | None] = mapped_column(Text)


class SourceEvent(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "source_events"
    __table_args__ = (Index("ix_source_events_source", "source_id", "created_at"),)

    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    change_class: Mapped[str | None] = mapped_column(String(20))
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    details_json: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    fingerprint_before: Mapped[str | None] = mapped_column(String(64))
    fingerprint_after: Mapped[str | None] = mapped_column(String(64))


class QuarantineRecord(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "quarantine_records"
    __table_args__ = (Index("ix_quarantine_records_source", "source_id", "created_at"),)

    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    receipt_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("receipts.id", ondelete="SET NULL")
    )
    trigger: Mapped[str] = mapped_column(String(60), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    quarantined_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    quarantined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reinstated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reinstated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[str | None] = mapped_column(Text)
