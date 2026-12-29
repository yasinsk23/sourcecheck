# SourceCheck

**Permission you can prove.**

SourceCheck is an open-source, API-first permission verification and source-trust
platform. It detects license evidence for digital resources, keeps that evidence
traceable, and (in later milestones) turns authorized human review into signed,
machine-readable permission receipts.

> **Current status: Milestone 1 (foundation).** Automated license detection
> produces *preliminary findings* only. There is no receipt or "verified"
> verdict yet. See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).

## What works today

- FastAPI backend with a versioned REST API under `/v1` and OpenAPI docs.
- PostgreSQL schema (SQLAlchemy 2 + Alembic migration `0001_initial`).
- User registration, login, refresh-token rotation, logout, Argon2id passwords.
- Organization-level isolation with role-based access control
  (`owner`, `admin`, `reviewer`, `member`) and scoped API keys.
- Source registration for GitHub repositories with asynchronous analysis.
- GitHub adapter: repository metadata, latest commit, license metadata,
  license file text, release metadata, file fingerprints (SHA-256).
- Independent policy engine: SPDX normalization, license text detection,
  conflict detection, permission classification over 8 dimensions.
- Evidence storage with content hashes and immutable snapshots.
- Pending verification queue.
- Append-only audit log with hash chaining.
- Celery worker entry point for background analysis.
- 116 automated tests (unit + integration with a mocked GitHub API).

## Demonstrable workflow

User submits a GitHub repository URL -> SourceCheck retrieves metadata and
license evidence -> stores source revision and fingerprints -> the source
appears in the pending verification queue.

```bash
# 1. Register (creates a personal organization and returns tokens)
curl -s -X POST http://localhost:8000/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@example.com","password":"correct-horse-battery","display_name":"Dev"}'

TOKEN="<access_token from the response>"

# 2. Register a GitHub repository (analysis runs in the background)
curl -s -X POST http://localhost:8000/v1/sources \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"url":"https://github.com/psf/requests","category":"github_repository","intended_use":"commercial SaaS"}'

# 3. Check the source (analysis_status: analyzed, license_detected: Apache-2.0,
#    verification_state: pending_review, verdict: null)
curl -s http://localhost:8000/v1/sources/<source_id> -H "Authorization: Bearer $TOKEN"

# 4. Inspect the stored version, preliminary permission classification and evidence
curl -s http://localhost:8000/v1/sources/<source_id>/versions -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8000/v1/sources/<source_id>/evidence -H "Authorization: Bearer $TOKEN"

# 5. The source is now in the pending review queue
curl -s http://localhost:8000/v1/verification/queue -H "Authorization: Bearer $TOKEN"
```

Any `verdict` stays `null` after automated analysis. A verdict is only set by
authorized human review, which arrives in the next milestone.

## Quick start

### Option A: Docker Compose (PostgreSQL + Redis + API + worker)

```bash
cp .env.example .env        # set SOURCECHECK_JWT_SECRET
docker compose up --build
```

The API starts on `http://localhost:8000`, applies migrations on start, and
serves OpenAPI at `/openapi.json` and Swagger UI at `/docs`.

### Option B: Local Python

```bash
cd backend
python -m venv .venv && source .venv/Scripts/activate   # Linux/macOS: .venv/bin/activate
pip install -r requirements-dev.txt

# Without a local PostgreSQL, SQLite can be used for development:
export SOURCECHECK_DATABASE_URL="sqlite+pysqlite:///./sourcecheck-dev.db"
export SOURCECHECK_JWT_SECRET="a-long-random-secret-for-local-dev"

alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

With PostgreSQL, set `SOURCECHECK_DATABASE_URL` to
`postgresql+psycopg://sourcecheck:sourcecheck@localhost:5432/sourcecheck`.

### Run the tests

```bash
cd backend
python -m pytest
python -m pytest --cov=app.policy_engine --cov=app.adapters --cov=app.services --cov=app.core
```

Tests use SQLite and a mocked GitHub HTTP transport. They do not need network
access. They do not replace the PostgreSQL/Redis integration run in Docker.

## API overview (milestone 1)

| Method | Path | Description |
| --- | --- | --- |
| POST | `/v1/auth/register` | Create user, personal organization, token pair |
| POST | `/v1/auth/login` | Sign in, returns access + refresh tokens |
| POST | `/v1/auth/refresh` | Rotate refresh token (old token is revoked) |
| POST | `/v1/auth/logout` | Revoke a refresh token |
| GET | `/v1/auth/me` | Current user and memberships |
| POST | `/v1/api-keys` | Create a scoped API key (admin) |
| GET | `/v1/api-keys` | List organization API keys (admin) |
| DELETE | `/v1/api-keys/{id}` | Revoke an API key (admin) |
| POST | `/v1/sources` | Register a source (202, returns analysis job id) |
| GET | `/v1/sources` | List with search, filters, sorting, cursor pagination |
| GET | `/v1/sources/{id}` | Source details and analysis status |
| PATCH | `/v1/sources/{id}` | Update intended use and monitoring settings |
| DELETE | `/v1/sources/{id}` | Soft delete (admin) |
| POST | `/v1/sources/{id}/analyze` | Re-run analysis (202) |
| GET | `/v1/sources/{id}/versions` | Source version history with fingerprints |
| GET | `/v1/sources/{id}/evidence` | Evidence metadata (no private content) |
| GET | `/v1/verification/queue` | Sources waiting for human review |
| GET | `/v1/verification/{source_id}` | Current verification state, latest review, current decisions |
| GET | `/v1/verification/{source_id}/history` | All reviews and decisions for a source |
| POST | `/v1/verification/{source_id}/review` | Submit a human review and permission decision (reviewer or higher, signed-in user) |
| POST | `/v1/evidence/{evidence_id}/review` | Accept, reject or dispute evidence (reviewer or higher, signed-in user) |
| GET | `/healthz` | Health check |

Conventions:

- Authentication: `Authorization: Bearer <access token>` or `X-API-Key: sc_...`.
- Organization selection for multi-org users: `X-Organization-Id` header.
- Errors use one shape: `{"error": {"code", "message", "details", "correlation_id"}}`.
- `X-Correlation-ID` is accepted and echoed (or generated) for every request.
- API key scopes: `sources:read`, `sources:write`, `verification:read`, `evidence:read`.

## Repository layout

```
backend/
  app/
    main.py            FastAPI app factory, error handlers, correlation IDs
    config.py          Settings (SOURCECHECK_* environment variables)
    db.py              Engine and session helpers
    api/               HTTP layer (deps, v1 routers)
    domain/enums.py    Shared enums (verdicts, states, dimensions)
    models/            SQLAlchemy 2 models (20+ tables)
    schemas/           Pydantic request/response models
    services/          Business logic (auth, sources, audit)
    adapters/          Source adapter interface + GitHub adapter + registry
    policy_engine/     Pure Python license/policy engine (no web or DB deps)
    worker/            Celery app and tasks
  alembic/             Migrations (0001_initial)
  tests/               Unit and integration tests
docs/
  IMPLEMENTATION_STATUS.md
  ARCHITECTURE.md
docker-compose.yml
Dockerfile
```

## Safety and honesty rules built into the code

- Automated analysis never sets a `verdict` or `verification_state=decided`.
- Missing or unmodeled licenses evaluate to `UNKNOWN` across all dimensions.
- Conflicting metadata/file licenses are flagged and evaluate to `UNKNOWN`.
- Public availability is never treated as permission.
- External URLs are checked against an allowlist and SSRF rules (no localhost,
  private IPs, credentials, or non-HTTP(S) schemes).
- Only https GitHub URLs are accepted; GitHub API responses are size-limited.
- Evidence items keep content hashes and snapshots; they are never overwritten.
- Audit events are append-only and hash-chained; verification recomputes the chain.
- Secrets (passwords, API keys, tokens) are hashed and never returned after creation.

## Human review

A signed-in user with role `reviewer`, `admin` or `owner` submits a review at
`POST /v1/verification/{source_id}/review`. A decision review must state all 8
permission dimensions, a written reason, a future expiry, and conditions for
every `allowed_with_conditions` dimension. The outcome must match the verdict
derived from the dimension states. `evidence_requested` returns the source to
the queue; `rejected` records the outcome with no verdict. Every review writes
an audit event. API keys cannot submit reviews.

## Not yet implemented (later milestones)

Ed25519-signed permission
receipts, badges and public verification pages, freshness monitoring and
quarantine, webhooks, MCP server, Python SDK, React dashboard, dataset/font/model
adapters, rate limiting, idempotency keys, S3 evidence storage, request-level
signing keys, and audit checkpoints. See
[docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).

## License

Apache-2.0. See [LICENSE](LICENSE).
