"""Evidence and snapshot models."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import EvidenceStatus
from app.models.base import Base, CreatedAt, JSONType, Timestamps, UUIDPrimaryKey


class Evidence(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "evidence"
    __table_args__ = (Index("ix_evidence_source_created", "source_id", "created_at"),)

    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    source_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source_versions.id", ondelete="SET NULL")
    )
    evidence_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=EvidenceStatus.UNREVIEWED)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    url: Mapped[str | None] = mapped_column(String(2048))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    snapshot_ref: Mapped[str | None] = mapped_column(String(300))
    extracted_json: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    is_private: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_notes: Mapped[str | None] = mapped_column(Text)


class EvidenceSnapshot(UUIDPrimaryKey, CreatedAt, Base):
    """Immutable stored copy of an evidence item.

    ``content`` holds the snapshot text until the S3-compatible storage
    backend arrives. Access is restricted to authorized organization members.
    """

    __tablename__ = "evidence_snapshots"
    __table_args__ = (Index("ix_evidence_snapshots_evidence", "evidence_id"),)

    evidence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False
    )
    storage_key: Mapped[str | None] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(120), nullable=False, default="text/plain")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[str | None] = mapped_column(Text)
