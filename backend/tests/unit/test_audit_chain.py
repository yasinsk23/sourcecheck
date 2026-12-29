import uuid

from sqlalchemy import select

from app.db import session_scope
from app.models.governance import AuditEvent
from app.services import audit


def test_audit_chain_is_valid_and_tamper_evident():
    with session_scope() as db:
        audit.record_audit_event(db, action="source.registered", resource_type="source", resource_id="1")
        audit.record_audit_event(db, action="source.analyzed", resource_type="source", resource_id="1")
        audit.record_audit_event(
            db,
            action="source.deleted",
            resource_type="source",
            resource_id="1",
            reason="test",
            previous_state={"deleted_at": None},
            new_state={"deleted_at": "now"},
        )

    with session_scope() as db:
        valid, bad_index = audit.verify_audit_chain(db)
        assert valid is True
        assert bad_index == -1
        events = db.execute(select(AuditEvent).order_by(AuditEvent.created_at.asc())).scalars().all()
        assert len(events) == 3
        assert events[0].prev_hash == audit.GENESIS_HASH
        assert events[1].prev_hash == events[0].event_hash
        assert events[2].prev_hash == events[1].event_hash

        # Tamper with the middle event directly in the table.
        events[1].previous_state = {"tampered": True}
        db.flush()

    with session_scope() as db:
        valid, bad_index = audit.verify_audit_chain(db)
        assert valid is False
        assert bad_index == 1  # the tampered event is the second link in the chain


def test_audit_event_records_actor_and_org():
    actor_id = uuid.uuid4()
    with session_scope() as db:
        event = audit.record_audit_event(
            db, action="test.event", resource_type="test", actor_id=actor_id
        )
        db.flush()
        assert event.actor_id == actor_id
        assert event.event_hash
