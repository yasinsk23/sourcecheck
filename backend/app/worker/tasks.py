"""Celery tasks. Tasks are idempotent: duplicate analysis reuses matching state."""

from __future__ import annotations

import uuid

from app.worker.celery_app import celery_app


@celery_app.task(
    bind=True,
    name="sourcecheck.analyze_source",
    max_retries=3,
    default_retry_delay=30,
    acks_late=True,
)
def analyze_source_task(self, source_id: str) -> str:
    from app.services.sources import run_analysis_job

    run_analysis_job(uuid.UUID(source_id))
    return source_id
