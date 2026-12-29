"""Audit log service with hash chaining.

The service only inserts events. It never updates or deletes them. A hash
chain (prev_hash -> event_hash) makes later changes detectable. This is not a
claim of immutability against a privileged database administrator.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import correlation_id_ctx
from app.models.governance import AuditEvent

GENESIS_HASH = "0" * 64


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def compute_event_hash(
    *,
    prev_hash: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None,
    actor_id: uuid.UUID | None,
    organization_id: uuid.UUID | None,
    created_at: str,
    previous_state: dict | None,
    new_state: dict | None,
    reason: str | None,
    correlation_id: str | None,
) -> str:
    import hashlib

    body = _canonical(
        {
            "prev_hash": prev_hash or "",
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "actor_id": str(actor_id) if actor_id else None,
            "organization_id": str(organization_id) if organization_id else None,
            "created_at": created_at,
            "previous_state": previous_state,
            "new_state": new_state,
            "reason": reason,
            "correlation_id": correlation_id,
        }
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def record_audit_event(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    actor_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    previous_state: dict | None = None,
    new_state: dict | None = None,
    reason: str | None = None,
) -> AuditEvent:
    # Flush pending events so the chain includes earlier events from this session.
    db.flush()
    prev_hash = _chain_tip(db)
    created_at = datetime.now(UTC)
    correlation_id = correlation_id_ctx.get()
    event_hash = compute_event_hash(
        prev_hash=prev_hash,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        actor_id=actor_id,
        organization_id=organization_id,
        created_at=created_at.isoformat(),
        previous_state=previous_state,
        new_state=new_state,
        reason=reason,
        correlation_id=correlation_id,
    )
    event = AuditEvent(
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        actor_id=actor_id,
        organization_id=organization_id,
        created_at=created_at,
        previous_state=previous_state,
        new_state=new_state,
        reason=reason,
        correlation_id=correlation_id,
        prev_hash=prev_hash,
        event_hash=event_hash,
    )
    db.add(event)
    return event


def _chain_tip(db: Session) -> str:
    """Find the event hash that no other event links to (the chain tip).

    A linear scan avoids ordering problems when two events share the same
    timestamp (coarse system clocks) and is deterministic.
    """
    rows = db.execute(select(AuditEvent.event_hash, AuditEvent.prev_hash)).all()
    if not rows:
        return GENESIS_HASH
    hashes = {row[0] for row in rows}
    linked = {row[1] for row in rows if row[1]}
    tips = hashes - linked
    if len(tips) == 1:
        return next(iter(tips))
    # More than one tip means a fork (or legacy data). Link to the newest event
    # so that later verification still reports the inconsistency.
    newest = db.execute(
        select(AuditEvent.event_hash).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(1)
    ).scalar_one()
    return newest


def verify_audit_chain(db: Session) -> tuple[bool, int]:
    """Recompute the hash chain by following prev_hash links from genesis.

    Returns (is_valid, number of valid events before the first problem, or -1).
    """
    events = list(db.execute(select(AuditEvent)).scalars().all())
    by_prev: dict[str, list[AuditEvent]] = {}
    for event in events:
        by_prev.setdefault(event.prev_hash or GENESIS_HASH, []).append(event)

    prev = GENESIS_HASH
    checked = 0
    while prev in by_prev:
        candidates = by_prev[prev]
        if len(candidates) != 1:
            return False, checked  # fork: two events share the same predecessor
        event = candidates[0]
        created_at = event.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        expected = compute_event_hash(
            prev_hash=prev,
            action=event.action,
            resource_type=event.resource_type,
            resource_id=event.resource_id,
            actor_id=event.actor_id,
            organization_id=event.organization_id,
            created_at=created_at.isoformat(),
            previous_state=event.previous_state,
            new_state=event.new_state,
            reason=event.reason,
            correlation_id=event.correlation_id,
        )
        if event.event_hash != expected:
            return False, checked
        prev = event.event_hash
        checked += 1
    if checked != len(events):
        return False, checked  # unlinked or orphaned events exist
    return True, -1
