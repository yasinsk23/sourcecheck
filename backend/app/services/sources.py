"""Source registration, analysis, querying and evidence storage."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.adapters.base import EvidenceDraft, NormalizedSource
from app.adapters.registry import get_adapter, validate_supported_category
from app.config import get_settings
from app.core.errors import ConflictError, NotFoundError, SourceCheckError, ValidationError
from app.core.logging import correlation_id_ctx
from app.core.pagination import decode_cursor, encode_cursor
from app.domain.enums import (
    AnalysisStatus,
    EvidenceStatus,
    EvidenceType,
    SourceCategory,
    VerificationState,
)
from app.models.evidence import Evidence, EvidenceSnapshot
from app.models.sources import Source, SourceVersion
from app.policy_engine import conflicts as license_conflicts
from app.policy_engine import evaluator, parser as license_parser
from app.services import audit

SORT_OPTIONS = {
    "created_at_desc": (Source.created_at, "desc"),
    "created_at_asc": (Source.created_at, "asc"),
    "updated_at_desc": (Source.updated_at, "desc"),
    "name_asc": (Source.name, "asc"),
    "name_desc": (Source.name, "desc"),
}
QUEUE_STATES = (VerificationState.PENDING_REVIEW.value, VerificationState.IN_REVIEW.value, VerificationState.REVALIDATION_REQUIRED.value)


@dataclass(frozen=True)
class SourcePage:
    items: list[Source]
    next_cursor: str | None


def _normalized_from_source(source: Source) -> NormalizedSource:
    if source.category == SourceCategory.GITHUB_REPOSITORY.value and ":" in source.canonical_id:
        slug = source.canonical_id.split(":", 1)[1]
        owner, _, repo = slug.partition("/")
        return NormalizedSource(
            provider=source.provider,
            category=source.category,
            canonical_id=source.canonical_id,
            url=source.url,
            owner=owner,
            name=repo,
        )
    raise ValidationError("The stored source cannot be normalized for analysis.")


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------
def register_source(
    db: Session,
    *,
    organization_id: uuid.UUID,
    actor_id: uuid.UUID,
    url: str,
    category: str = SourceCategory.GITHUB_REPOSITORY.value,
    intended_use: str | None = None,
) -> Source:
    validate_supported_category(category)
    adapter = get_adapter(category)
    normalized = adapter.validate_url(url)

    existing = db.execute(
        select(Source).where(
            Source.organization_id == organization_id,
            Source.canonical_id == normalized.canonical_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError(
            "This source is already registered in your organization.",
            details={"source_id": str(existing.id), "deleted": existing.deleted_at is not None},
        )

    source = Source(
        organization_id=organization_id,
        created_by=actor_id,
        category=normalized.category,
        provider=normalized.provider,
        url=normalized.url,
        canonical_id=normalized.canonical_id,
        name=normalized.name if normalized.provider != "github" else f"{normalized.owner}/{normalized.name}",
        intended_use=(intended_use or "").strip() or None,
        analysis_status=AnalysisStatus.PENDING.value,
        verification_state=VerificationState.UNVERIFIED.value,
        operational_status="active",
    )
    db.add(source)
    db.flush()
    audit.record_audit_event(
        db,
        action="source.registered",
        resource_type="source",
        resource_id=str(source.id),
        actor_id=actor_id,
        organization_id=organization_id,
        new_state={
            "url": source.url,
            "canonical_id": source.canonical_id,
            "category": source.category,
            "intended_use": source.intended_use,
        },
    )
    db.flush()
    return source


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
def _store_evidence(
    db: Session,
    *,
    source: Source,
    version: SourceVersion,
    draft: EvidenceDraft,
    actor_id: uuid.UUID | None,
) -> Evidence:
    content_hash = draft.content_hash
    existing = db.execute(
        select(Evidence).where(
            Evidence.source_id == source.id,
            Evidence.evidence_type == draft.evidence_type.value,
            Evidence.content_hash == content_hash,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    now = datetime.now(UTC)
    evidence = Evidence(
        source_id=source.id,
        source_version_id=version.id,
        evidence_type=draft.evidence_type.value,
        status=EvidenceStatus.UNREVIEWED.value,
        title=draft.title,
        url=draft.url,
        retrieved_at=now,
        content_hash=content_hash,
        snapshot_ref=None,
        extracted_json=dict(draft.extracted),
        is_private=draft.is_private,
        created_by=actor_id,
    )
    db.add(evidence)
    db.flush()
    if draft.content is not None:
        snapshot = EvidenceSnapshot(
            evidence_id=evidence.id,
            storage_key=None,
            content_type=draft.content_type,
            size_bytes=len(draft.content_bytes),
            sha256=content_hash,
            content=draft.content,
        )
        db.add(snapshot)
        db.flush()
        evidence.snapshot_ref = f"snapshot:{snapshot.id}"
    audit.record_audit_event(
        db,
        action="evidence.added",
        resource_type="evidence",
        resource_id=str(evidence.id),
        actor_id=actor_id,
        organization_id=source.organization_id,
        new_state={
            "source_id": str(source.id),
            "evidence_type": evidence.evidence_type,
            "content_hash": evidence.content_hash,
            "status": evidence.status,
        },
    )
    return evidence


def _license_draft(drafts: list[EvidenceDraft]) -> EvidenceDraft | None:
    for draft in drafts:
        if draft.evidence_type == EvidenceType.REPOSITORY_LICENSE_FILE:
            return draft
    return None


def _record_failed_analysis(
    db: Session, source: Source, error: SourceCheckError, actor_id: uuid.UUID | None
) -> None:
    previous_state = {"analysis_status": source.analysis_status}
    source.analysis_status = AnalysisStatus.FAILED.value
    source.analysis_error = error.message
    audit.record_audit_event(
        db,
        action="source.analysis_failed",
        resource_type="source",
        resource_id=str(source.id),
        actor_id=actor_id,
        organization_id=source.organization_id,
        previous_state=previous_state,
        new_state={"analysis_status": source.analysis_status},
        reason=error.message,
    )


async def analyze_source(db: Session, source_id: uuid.UUID, actor_id: uuid.UUID | None = None) -> Source:
    """Fetch metadata, store a source version, evidence and a preliminary finding.

    Expected provider errors are recorded on the source (analysis_status=failed)
    and do not raise. Unexpected errors are recorded and re-raised.
    """
    source = db.get(Source, source_id)
    if source is None or source.deleted_at is not None:
        raise NotFoundError("Source not found.")

    previous_state = {"analysis_status": source.analysis_status}
    source.analysis_status = AnalysisStatus.ANALYZING.value
    source.analysis_error = None
    db.flush()

    try:
        adapter = get_adapter(source.category, get_settings())
        normalized = _normalized_from_source(source)
        metadata = await adapter.fetch_metadata(normalized)
        drafts = await adapter.collect_evidence(normalized, metadata)
        fingerprint = adapter.calculate_fingerprint(metadata)

        license_draft = _license_draft(drafts)
        license_text = license_draft.content if license_draft else None
        detection = license_parser.detect_license(
            metadata_license=metadata.raw.get("license"),
            license_text=license_text,
            license_filename=metadata.license_file_path,
        )
        conflict_list = license_conflicts.detect_license_conflicts(
            detection, metadata_license_declared=metadata.license_declared
        )
        assessment = evaluator.evaluate_license(detection.spdx_id, detection_confidence=detection.confidence)
        preliminary = {
            "detection": {
                "spdx_id": detection.spdx_id,
                "confidence": detection.confidence,
                "method": detection.method,
                "metadata_spdx": detection.metadata_spdx,
                "file_spdx": detection.file_spdx,
                "conflict": detection.conflict,
                "signals": detection.signals,
                "notes": detection.notes,
            },
            "conflicts": [conflict.to_dict() for conflict in conflict_list],
            "preliminary_permission": assessment.to_dict(),
        }

        now = datetime.now(UTC)
        current = db.get(SourceVersion, source.current_version_id) if source.current_version_id else None
        if current is not None and current.fingerprint == fingerprint.primary and current.commit_sha == metadata.revision:
            version = current
            version.metadata_json = {**(version.metadata_json or {}), "preliminary": preliminary}
        else:
            db.execute(
                SourceVersion.__table__.update()
                .where(SourceVersion.source_id == source.id, SourceVersion.is_current.is_(True))
                .values(is_current=False)
            )
            label = (metadata.revision or "")[:12] or f"snapshot-{now.strftime('%Y%m%d%H%M%S')}"
            version = SourceVersion(
                source_id=source.id,
                version_label=label,
                commit_sha=metadata.revision,
                default_branch=metadata.default_branch,
                license_spdx=detection.spdx_id,
                license_name=metadata.license_name,
                license_file_path=metadata.license_file_path,
                metadata_json={"source": metadata.raw, "preliminary": preliminary},
                files_json=fingerprint.components,
                fingerprint=fingerprint.primary,
                is_current=True,
                fetched_at=now,
            )
            db.add(version)
            db.flush()

        for draft in drafts:
            _store_evidence(db, source=source, version=version, draft=draft, actor_id=actor_id)

        source.name = metadata.name or source.name
        source.description = metadata.description
        source.license_detected = detection.spdx_id
        source.license_detection_confidence = detection.confidence
        source.current_version_id = version.id
        source.analysis_status = AnalysisStatus.ANALYZED.value
        source.analysis_error = None
        source.analyzed_at = now
        if source.verification_state == VerificationState.UNVERIFIED.value:
            source.verification_state = VerificationState.PENDING_REVIEW.value

        audit.record_audit_event(
            db,
            action="source.analyzed",
            resource_type="source",
            resource_id=str(source.id),
            actor_id=actor_id,
            organization_id=source.organization_id,
            previous_state=previous_state,
            new_state={
                "analysis_status": source.analysis_status,
                "source_version_id": str(version.id),
                "fingerprint": fingerprint.primary,
                "license_detected": source.license_detected,
                "detection_confidence": source.license_detection_confidence,
                "preliminary_verdict": assessment.verdict.value,
                "conflicts": [conflict.code for conflict in conflict_list],
            },
        )
        return source
    except SourceCheckError as error:
        _record_failed_analysis(db, source, error, actor_id)
        return source
    except Exception as error:  # noqa: BLE001 - record then re-raise
        _record_failed_analysis(
            db, source, SourceCheckError(f"Unexpected analysis error: {type(error).__name__}"), actor_id
        )
        raise


def run_analysis_job(source_id: uuid.UUID) -> None:
    """Entry point for background workers (API background task or Celery)."""
    from app.db import session_scope

    token = correlation_id_ctx.set(correlation_id_ctx.get() or f"job-{uuid.uuid4()}")
    try:
        with session_scope() as db:
            import asyncio

            asyncio.run(analyze_source(db, source_id))
    finally:
        correlation_id_ctx.reset(token)


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------
def get_source(db: Session, *, organization_id: uuid.UUID, source_id: uuid.UUID) -> Source:
    source = db.get(Source, source_id)
    if source is None or source.organization_id != organization_id or source.deleted_at is not None:
        raise NotFoundError("Source not found.")
    return source


def list_sources(
    db: Session,
    *,
    organization_id: uuid.UUID,
    q: str | None = None,
    category: str | None = None,
    provider: str | None = None,
    license: str | None = None,
    analysis_status: str | None = None,
    verification_state: str | None = None,
    operational_status: str | None = None,
    sort: str = "created_at_desc",
    limit: int = 25,
    cursor: str | None = None,
) -> SourcePage:
    if sort not in SORT_OPTIONS:
        raise ValidationError(f"Unknown sort option '{sort}'.", details={"allowed": sorted(SORT_OPTIONS)})
    column, direction = SORT_OPTIONS[sort]
    query = select(Source).where(Source.organization_id == organization_id, Source.deleted_at.is_(None))
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(
                Source.name.ilike(pattern),
                Source.url.ilike(pattern),
                Source.canonical_id.ilike(pattern),
                Source.description.ilike(pattern),
            )
        )
    if category:
        query = query.where(Source.category == category)
    if provider:
        query = query.where(Source.provider == provider)
    if license:
        query = query.where(Source.license_detected == license)
    if analysis_status:
        query = query.where(Source.analysis_status == analysis_status)
    if verification_state:
        query = query.where(Source.verification_state == verification_state)
    if operational_status:
        query = query.where(Source.operational_status == operational_status)

    if cursor:
        raw_value, last_id = decode_cursor(cursor)
        try:
            value: object
            if column.type.python_type is datetime:
                value = datetime.fromisoformat(raw_value)
            else:
                value = raw_value
        except ValueError as exc:
            raise ValidationError("The pagination cursor is not valid.") from exc
        if column.type.python_type is datetime and getattr(value, "tzinfo", None) is None:
            value = value.replace(tzinfo=UTC)
        if direction == "desc":
            query = query.where(
                or_(column < value, and_(column == value, Source.id < last_id))
            )
        else:
            query = query.where(
                or_(column > value, and_(column == value, Source.id > last_id))
            )

    order_clause = column.desc() if direction == "desc" else column.asc()
    query = query.order_by(order_clause, Source.id.desc() if direction == "desc" else Source.id.asc())
    query = query.limit(limit + 1)
    rows = list(db.execute(query).scalars())
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        last = rows[-1]
        value = getattr(last, column.key)
        if isinstance(value, datetime) and value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        next_cursor = encode_cursor(value.isoformat() if isinstance(value, datetime) else str(value), last.id)
    return SourcePage(items=rows, next_cursor=next_cursor)


def list_queue(
    db: Session, *, organization_id: uuid.UUID, limit: int = 25, cursor: str | None = None
) -> SourcePage:
    query = select(Source).where(
        Source.organization_id == organization_id,
        Source.deleted_at.is_(None),
        Source.verification_state.in_(QUEUE_STATES),
        Source.analysis_status == AnalysisStatus.ANALYZED.value,
    )
    if cursor:
        raw_value, last_id = decode_cursor(cursor)
        try:
            value = datetime.fromisoformat(raw_value)
        except ValueError as exc:
            raise ValidationError("The pagination cursor is not valid.") from exc
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        query = query.where(
            or_(Source.created_at > value, and_(Source.created_at == value, Source.id > last_id))
        )
    query = query.order_by(Source.created_at.asc(), Source.id.asc()).limit(limit + 1)
    rows = list(db.execute(query).scalars())
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        last = rows[-1]
        value = last.created_at if last.created_at.tzinfo else last.created_at.replace(tzinfo=UTC)
        next_cursor = encode_cursor(value.isoformat(), last.id)
    return SourcePage(items=rows, next_cursor=next_cursor)


def list_versions(db: Session, *, organization_id: uuid.UUID, source_id: uuid.UUID) -> list[SourceVersion]:
    get_source(db, organization_id=organization_id, source_id=source_id)
    return list(
        db.execute(
            select(SourceVersion)
            .where(SourceVersion.source_id == source_id)
            .order_by(SourceVersion.fetched_at.desc(), SourceVersion.id.desc())
        ).scalars()
    )


def list_evidence(db: Session, *, organization_id: uuid.UUID, source_id: uuid.UUID) -> list[Evidence]:
    get_source(db, organization_id=organization_id, source_id=source_id)
    return list(
        db.execute(
            select(Evidence)
            .where(Evidence.source_id == source_id)
            .order_by(Evidence.retrieved_at.desc(), Evidence.id.desc())
        ).scalars()
    )


def update_source(
    db: Session,
    *,
    organization_id: uuid.UUID,
    source_id: uuid.UUID,
    actor_id: uuid.UUID,
    intended_use: str | None = None,
    monitoring_enabled: bool | None = None,
    monitoring_interval_minutes: int | None = None,
) -> Source:
    source = get_source(db, organization_id=organization_id, source_id=source_id)
    previous: dict = {}
    new: dict = {}
    if intended_use is not None:
        previous["intended_use"] = source.intended_use
        source.intended_use = intended_use.strip() or None
        new["intended_use"] = source.intended_use
    if monitoring_enabled is not None:
        previous["monitoring_enabled"] = source.monitoring_enabled
        source.monitoring_enabled = monitoring_enabled
        new["monitoring_enabled"] = monitoring_enabled
    if monitoring_interval_minutes is not None:
        previous["monitoring_interval_minutes"] = source.monitoring_interval_minutes
        source.monitoring_interval_minutes = monitoring_interval_minutes
        new["monitoring_interval_minutes"] = monitoring_interval_minutes
    if new:
        audit.record_audit_event(
            db,
            action="source.updated",
            resource_type="source",
            resource_id=str(source.id),
            actor_id=actor_id,
            organization_id=organization_id,
            previous_state=previous,
            new_state=new,
        )
    return source


def delete_source(
    db: Session, *, organization_id: uuid.UUID, source_id: uuid.UUID, actor_id: uuid.UUID
) -> None:
    source = get_source(db, organization_id=organization_id, source_id=source_id)
    previous = {"deleted_at": None}
    source.deleted_at = datetime.now(UTC)
    audit.record_audit_event(
        db,
        action="source.deleted",
        resource_type="source",
        resource_id=str(source.id),
        actor_id=actor_id,
        organization_id=organization_id,
        previous_state=previous,
        new_state={"deleted_at": source.deleted_at.isoformat()},
    )
