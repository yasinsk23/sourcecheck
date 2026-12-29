"""Tests for the background analysis entry point."""

import uuid

from sqlalchemy import select

from app.db import session_scope
from app.models.evidence import Evidence
from app.models.sources import Source, SourceVersion
from app.services import sources as source_service
from tests.helpers import RepoSpec, auth_headers, register, register_github_source


def test_run_analysis_job_is_idempotent(client, github):
    github.add(RepoSpec())
    token = register(client)["access_token"]
    source_id = uuid.UUID(register_github_source(client, token).json()["source"]["id"])

    source_service.run_analysis_job(source_id)
    source_service.run_analysis_job(source_id)

    with session_scope() as db:
        versions = db.execute(select(SourceVersion).where(SourceVersion.source_id == source_id)).scalars().all()
        evidence = db.execute(select(Evidence).where(Evidence.source_id == source_id)).scalars().all()
        source = db.get(Source, source_id)
        assert len(versions) == 1
        assert len(evidence) == 2
        assert source.analysis_status == "analyzed"
        assert source.verification_state == "pending_review"


def test_run_analysis_job_records_provider_failure(github):
    github.repos.clear()
    with session_scope() as db:
        from app.models.identity import Membership, Organization, User
        from app.core import security

        user = User(email="worker@example.com", password_hash=security.hash_password("correct-horse-battery"), display_name="Worker")
        db.add(user)
        db.flush()
        org = Organization(name="Worker Org", slug="worker-org")
        db.add(org)
        db.flush()
        db.add(Membership(user_id=user.id, organization_id=org.id, role="owner"))
        db.flush()
        from app.adapters.registry import get_adapter

        adapter = get_adapter("github_repository")
        normalized = adapter.validate_url("https://github.com/acme/gone")
        source = Source(
            organization_id=org.id,
            created_by=user.id,
            category="github_repository",
            provider="github",
            url=normalized.url,
            canonical_id=normalized.canonical_id,
            name="acme/gone",
            analysis_status="pending",
            verification_state="unverified",
            operational_status="active",
        )
        db.add(source)
        db.flush()
        source_id = source.id

    source_service.run_analysis_job(source_id)

    with session_scope() as db:
        source = db.get(Source, source_id)
        assert source.analysis_status == "failed"
        assert "not found" in source.analysis_error.lower()
        assert source.verification_state == "unverified"


def test_analyze_unknown_source_raises_not_found(client):
    import asyncio

    from app.core.errors import NotFoundError

    with session_scope() as db:
        try:
            asyncio.run(source_service.analyze_source(db, uuid.uuid4()))
            raise AssertionError("expected NotFoundError")
        except NotFoundError:
            pass
