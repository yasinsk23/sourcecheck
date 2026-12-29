# SourceCheck implementation status

This file records progress, decisions and gaps for each milestone. It is the
source of truth for "what is built" and "what is not built".

## Milestone 1 — Foundation (implemented in this change)

PRD section 36 deliverables:

| # | Deliverable | Status | Where |
| --- | --- | --- | --- |
| 1 | Repository structure | Done | `backend/`, `docs/`, root config files |
| 2 | FastAPI application | Done | `backend/app/main.py` |
| 3 | PostgreSQL integration | Done (SQLAlchemy 2, psycopg 3) | `backend/app/db.py` |
| 4 | SQLAlchemy models and Alembic migrations | Done | `backend/app/models/`, `backend/alembic/versions/0001_initial_initial_schema.py` |
| 5 | User authentication and basic RBAC | Done | `app/services/auth.py`, `app/api/deps.py` |
| 6 | Source registration | Done | `app/services/sources.py`, `app/api/v1/sources.py` |
| 7 | GitHub source adapter | Done | `app/adapters/github.py` |
| 8 | Automated license metadata detection | Done | `app/policy_engine/` |
| 9 | Evidence storage metadata | Done | `app/models/evidence.py`, `_store_evidence` |
| 10 | Initial permission classification schema | Done | `app/policy_engine/rules.py`, `evaluator.py` |
| 11 | Unit and integration tests | Done (116 tests) | `backend/tests/` |
| 12 | Docker Compose environment | Done (not run here: no Docker on this machine) | `docker-compose.yml`, `backend/Dockerfile` |

Demonstrable workflow: GitHub URL -> metadata + license evidence -> stored
source version + fingerprints -> source in pending verification queue. Covered
by `tests/integration/test_sources_api.py::test_github_registration_reaches_pending_review_queue`.

### What was verified in this environment

- `pytest`: 116 passed (SQLite test database, mocked GitHub transport).
- `alembic upgrade head`, `alembic downgrade base`, `alembic upgrade head`
  against an empty SQLite database (validates the migration file syntax and
  downgrade symmetry; PostgreSQL was not available here).
- `uvicorn app.main:app` starts; `GET /healthz` returns `{"status":"ok"}`;
  `/openapi.json` and `/docs` return 200.
- Coverage of `app.policy_engine`, `app.adapters`, `app.services`, `app.core`:
  89% (target: >= 85% for core/policy modules).

### Not verified here

- `docker compose up` (Docker is not installed on this machine).
- PostgreSQL-specific behavior (JSONB, `Uuid`, batch-disabled DDL, real
  concurrency). Models use dialect variants; the migration targets PostgreSQL.
- Live GitHub API calls (the adapter is tested through `httpx.MockTransport`;
  one real call can be checked with `SOURCECHECK_GITHUB_TOKEN` set).
- Celery worker consuming from Redis.

## Schema

All 20 PRD tables exist in the initial migration:

`users`, `organizations`, `memberships`, `api_keys`, `sources`,
`source_versions`, `evidence`, `evidence_snapshots`, `verification_reviews`,
`permission_decisions`, `receipts`, `receipt_versions`, `audit_events`,
`freshness_checks`, `source_events`, `quarantine_records`, `notifications`,
`signing_keys`, `webhook_endpoints`, `webhook_deliveries`.

Extra table: `refresh_tokens` (server-side refresh token records for rotation
and revocation; not in the PRD table list).

Tables with service or API logic: `users`, `organizations`, `memberships`,
`api_keys`, `refresh_tokens`, `sources`, `source_versions`, `evidence`,
`evidence_snapshots`, `verification_reviews`, `permission_decisions`,
`audit_events`.

Tables for later milestones (receipts, freshness, quarantine, webhooks,
notifications, signing keys) exist in the schema but have no service or API
logic yet.

## Decisions and ambiguities (safest reasonable choice)

1. **Verdict threshold.** `RESTRICTED` is returned only when a *use* dimension
   (personal, commercial, modification, embedding, redistribution, derivative
   distribution) is `PROHIBITED`. A prohibition on sublicensing alone (for
   example GPL-family licenses) yields `CONDITIONAL`, because the work can still
   be used under stated conditions. Automated results are always marked
   `preliminary: true` and never written to `sources.verdict`.
2. **Attribution dimension.** `attribution` states whether attribution duties
   apply: `ALLOWED_WITH_CONDITIONS` with the required condition text, or
   `NOT_APPLICABLE` for public-domain dedications (Unlicense, CC0-1.0).
3. **License rules are code, not legal advice.** The policy engine models 20
   common SPDX licenses with explicit rules (`POLICY_VERSION = 2026-12-1`).
   Unknown licenses evaluate to `UNKNOWN` everywhere. No language model decides
   permissions.
4. **Default branch change = material.** A default branch switch changes the
   tree served to consumers, so `detect_changes` classifies it `MATERIAL`.
   Commit-only changes without license-relevant file changes are `COSMETIC` and
   therefore do not invalidate anything.
5. **Analysis scheduling.** Registration returns `202` and runs analysis as a
   FastAPI background task in the same process. A Celery task
   (`sourcecheck.analyze_source`) calls the same service for Docker deployments;
   the API does not yet dispatch to Celery directly because Celery/Redis are not
   available in the local test environment.
6. **Evidence snapshots.** `evidence_snapshots.content` stores snapshot text in
   the database until the S3-compatible storage backend is added; the access
   rule stays: never expose snapshot content or private evidence in public
   responses.
7. **Soft delete.** Deleting a source sets `deleted_at`. The canonical source id
   stays reserved for the organization (unique constraint), so re-registering
   the same repository returns `409` with `deleted: true`.
8. **Audit chain ordering.** Chain order is defined by `prev_hash` links, not
   timestamps, because Windows clocks can give two events the same timestamp.
   The chain tip is found by a linear scan (fine for current volumes; revisit
   with a dedicated sequence column if needed). Hash chaining detects edits; it
   does not make rows immutable against a database administrator.
9. **GitHub URL handling.** Only `https://github.com/<owner>/<repo>` URLs are
   accepted (optional `.git` suffix and extra path segments are ignored). URL
   validation uses a host allowlist and blocks credentials, non-HTTPS schemes,
   localhost, private IP ranges and path traversal in owner/repo names.
10. **Refreshing tokens.** Refresh tokens are opaque random strings stored as
    SHA-256 hashes with rotation and reuse rejection. Access tokens are JWTs
    with a 15-minute default lifetime.
11. **Idempotent analysis.** Re-analysis with the same fingerprint and commit
    SHA reuses the current source version and deduplicates evidence by content
    hash. A changed fingerprint creates a new `source_versions` row.
12. **Category scope.** Only `github_repository` is accepted; other categories
    return `422 unsupported_source` instead of pretending to analyze them.

## Milestone 2 — Human verification workflow (implemented)

| Deliverable | Status | Where |
| --- | --- | --- |
| `POST /v1/verification/{source_id}/review` | Done | `app/api/v1/verification.py` |
| `GET /v1/verification/{source_id}` and `/history` | Done | `app/api/v1/verification.py` |
| `POST /v1/evidence/{evidence_id}/review` | Done | `app/api/v1/evidence.py` |
| `verification_reviews` and `permission_decisions` persistence | Done | `app/services/verification.py` |
| Reviewer-only enforcement (`role >= reviewer`, signed-in user) | Done | `app/api/deps.py` (`require_human_role`) |
| Required decision reason and expiry, conditions per dimension | Done | `app/services/verification.py` |
| Audit events for every review action | Done | `review.completed`, `source.verification_updated`, `evidence.reviewed` |
| Integration tests | Done | `backend/tests/integration/test_verification_api.py` |

### Milestone 2 decisions

- A decision review (`approved`, `conditional_approval`, `restricted`,
  `unknown`) must provide all 8 permission dimensions exactly once, a reason
  of at least 5 characters, a future `expires_at`, and at least one condition
  for every `allowed_with_conditions` dimension. Conditions are rejected for
  other states.
- The outcome must match the verdict derived by `derive_verdict` from the
  submitted dimension states. This stops a reviewer from marking a source
  `verified` while a dimension is still conditional, prohibited or unknown.
- `evidence_requested` returns the source to `pending_review` and records no
  permission decision. `rejected` ends the review with `verdict = null` and
  `verification_state = decided`. Both require a written reason.
- A reviewer can review a source again. Previous reviews and decisions are kept
  in `/history`; the current decisions are always the set from the newest
  review that recorded decisions.
- Evidence review (`accepted`, `rejected`, `disputed`) requires a signed-in
  user with role `reviewer` or higher and written notes. `unreviewed` cannot
  be set through this endpoint. Evidence snapshot content is never returned.
- Review decisions cannot be made with an API key. `verification:read` API keys
  can read the verification view and history.
- Decision rows store the policy version from the preliminary finding and the
  source `intended_use` at decision time.

## Known gaps (planned for later milestones)

- **Milestone 2 follow-ups:** expiry is recorded and shown (`decision_expired`),
  but automatic expiry processing belongs to the monitoring milestone. Review
  assignment/claim (`in_review`) and a conditions editor UI are not built.
- **Milestone 3 (receipts):** immutable receipt versions, canonical JSON,
  SHA-256 hashing, Ed25519 signing, key management/rotation/revocation,
  `GET /receipts/*`, `GET /verify/{id}`, audit checkpoints.
- **Milestone 4 (monitoring):** scheduled freshness checks, `freshness_checks`
  and `source_events` usage, expiry, quarantine, reinstatement.
- **Milestone 5 (developer experience):** React dashboard, badges (SVG/PNG),
  public verification pages, webhooks, Python SDK.
- **Milestone 6:** MCP server, dataset adapter, security/performance testing.
- **API conventions not implemented yet:** idempotency keys, rate limiting,
  pagination on evidence/versions lists, sync trigger endpoint semantics.
- **Infrastructure:** Docker/PostgreSQL/Celery were not executed in this
  environment. CI workflow (GitHub Actions) not added yet.
- **Frontend:** intentionally not started in milestone 1.

## Next milestone (proposed)

Milestone 3: turn recorded permission decisions into immutable, signed
receipts (canonical JSON, SHA-256 payload hash, Ed25519 via `cryptography`,
key rotation and revocation, `GET /v1/receipts/*`, `GET /v1/verify/{id}`).
