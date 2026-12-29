"""Pydantic schemas for sources, versions, evidence and the verification queue."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SourceCreateRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    category: str = Field(default="github_repository", max_length=40)
    intended_use: str | None = Field(default=None, max_length=2000)


class SourceUpdateRequest(BaseModel):
    intended_use: str | None = Field(default=None, max_length=2000)
    monitoring_enabled: bool | None = None
    monitoring_interval_minutes: int | None = Field(default=None, ge=5, le=525600)


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    category: str
    provider: str
    url: str
    canonical_id: str
    name: str | None
    description: str | None
    intended_use: str | None
    license_detected: str | None
    license_detection_confidence: float | None
    analysis_status: str
    analysis_error: str | None
    analyzed_at: datetime | None
    verification_state: str
    verdict: str | None
    operational_status: str
    current_version_id: uuid.UUID | None
    monitoring_enabled: bool
    monitoring_interval_minutes: int
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class AnalysisJobOut(BaseModel):
    job_id: uuid.UUID
    source_id: uuid.UUID
    type: str = "source_analysis"
    status: str


class SourceRegistrationResponse(BaseModel):
    source: SourceOut
    job: AnalysisJobOut


class SourceListResponse(BaseModel):
    items: list[SourceOut]
    next_cursor: str | None


class SourceVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID
    version_label: str
    commit_sha: str | None
    default_branch: str | None
    license_spdx: str | None
    license_name: str | None
    license_file_path: str | None
    metadata: dict[str, Any] = Field(validation_alias="metadata_json")
    files: dict[str, Any] = Field(validation_alias="files_json")
    fingerprint: str
    is_current: bool
    fetched_at: datetime


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID
    source_version_id: uuid.UUID | None
    evidence_type: str
    status: str
    title: str
    url: str | None
    retrieved_at: datetime
    content_hash: str
    snapshot_ref: str | None
    extracted: dict[str, Any] = Field(validation_alias="extracted_json")
    is_private: bool
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    review_notes: str | None = None
    created_at: datetime = Field(validation_alias="retrieved_at")


class QueueResponse(BaseModel):
    items: list[SourceOut]
    next_cursor: str | None
