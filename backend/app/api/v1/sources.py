"""Source registration, analysis and evidence routes."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_access
from app.db import get_db
from app.domain.enums import MembershipRole
from app.schemas.sources import (
    AnalysisJobOut,
    EvidenceOut,
    SourceCreateRequest,
    SourceListResponse,
    SourceOut,
    SourceRegistrationResponse,
    SourceUpdateRequest,
    SourceVersionOut,
)
from app.services import sources as source_service

router = APIRouter(prefix="/sources", tags=["sources"])

_read = require_access("sources:read", MembershipRole.MEMBER)
_write = require_access("sources:write", MembershipRole.MEMBER)
_delete = require_access("sources:write", MembershipRole.ADMIN)


@router.post("", response_model=SourceRegistrationResponse, status_code=status.HTTP_202_ACCEPTED)
def register_source(
    body: SourceCreateRequest,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(_write),
    db: Session = Depends(get_db),
) -> SourceRegistrationResponse:
    source = source_service.register_source(
        db,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,  # type: ignore[arg-type]
        url=body.url,
        category=body.category,
        intended_use=body.intended_use,
    )
    db.commit()
    background_tasks.add_task(source_service.run_analysis_job, source.id)
    return SourceRegistrationResponse(
        source=SourceOut.model_validate(source),
        job=AnalysisJobOut(job_id=source.id, source_id=source.id, status="pending"),
    )


@router.get("", response_model=SourceListResponse)
def list_sources(
    q: str | None = Query(default=None, max_length=200),
    category: str | None = None,
    provider: str | None = None,
    license: str | None = None,
    analysis_status: str | None = None,
    verification_state: str | None = None,
    operational_status: str | None = None,
    sort: Literal["created_at_desc", "created_at_asc", "updated_at_desc", "name_asc", "name_desc"] = "created_at_desc",
    limit: int = Query(default=25, ge=1, le=100),
    cursor: str | None = None,
    ctx: AuthContext = Depends(_read),
    db: Session = Depends(get_db),
) -> SourceListResponse:
    page = source_service.list_sources(
        db,
        organization_id=ctx.organization_id,
        q=q,
        category=category,
        provider=provider,
        license=license,
        analysis_status=analysis_status,
        verification_state=verification_state,
        operational_status=operational_status,
        sort=sort,
        limit=limit,
        cursor=cursor,
    )
    return SourceListResponse(
        items=[SourceOut.model_validate(item) for item in page.items],
        next_cursor=page.next_cursor,
    )


@router.get("/{source_id}", response_model=SourceOut)
def get_source(
    source_id: uuid.UUID,
    ctx: AuthContext = Depends(_read),
    db: Session = Depends(get_db),
) -> SourceOut:
    source = source_service.get_source(db, organization_id=ctx.organization_id, source_id=source_id)
    return SourceOut.model_validate(source)


@router.patch("/{source_id}", response_model=SourceOut)
def update_source(
    source_id: uuid.UUID,
    body: SourceUpdateRequest,
    ctx: AuthContext = Depends(_write),
    db: Session = Depends(get_db),
) -> SourceOut:
    source = source_service.update_source(
        db,
        organization_id=ctx.organization_id,
        source_id=source_id,
        actor_id=ctx.user_id,  # type: ignore[arg-type]
        intended_use=body.intended_use,
        monitoring_enabled=body.monitoring_enabled,
        monitoring_interval_minutes=body.monitoring_interval_minutes,
    )
    db.commit()
    return SourceOut.model_validate(source)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(
    source_id: uuid.UUID,
    ctx: AuthContext = Depends(_delete),
    db: Session = Depends(get_db),
) -> Response:
    source_service.delete_source(
        db, organization_id=ctx.organization_id, source_id=source_id, actor_id=ctx.user_id  # type: ignore[arg-type]
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{source_id}/analyze", response_model=AnalysisJobOut, status_code=status.HTTP_202_ACCEPTED)
def analyze_source(
    source_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(_write),
    db: Session = Depends(get_db),
) -> AnalysisJobOut:
    source = source_service.get_source(db, organization_id=ctx.organization_id, source_id=source_id)
    background_tasks.add_task(source_service.run_analysis_job, source.id)
    return AnalysisJobOut(job_id=source.id, source_id=source.id, status="pending")


@router.get("/{source_id}/versions", response_model=list[SourceVersionOut])
def list_versions(
    source_id: uuid.UUID,
    ctx: AuthContext = Depends(_read),
    db: Session = Depends(get_db),
) -> list[SourceVersionOut]:
    versions = source_service.list_versions(
        db, organization_id=ctx.organization_id, source_id=source_id
    )
    return [SourceVersionOut.model_validate(version) for version in versions]


@router.get("/{source_id}/evidence", response_model=list[EvidenceOut])
def list_evidence(
    source_id: uuid.UUID,
    ctx: AuthContext = Depends(_read),
    db: Session = Depends(get_db),
) -> list[EvidenceOut]:
    evidence = source_service.list_evidence(
        db, organization_id=ctx.organization_id, source_id=source_id
    )
    return [EvidenceOut.model_validate(item) for item in evidence]
