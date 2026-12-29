# SourceCheck architecture (milestone 1)

Modular monolith. Business logic is independent of FastAPI; REST (and later
MCP) share the same service layer.

```mermaid
flowchart LR
    client[API client] --> api[FastAPI /v1 routers]
    api --> deps[Auth + RBAC dependencies]
    api --> services[Service layer]
    worker[Celery worker] --> services
    services --> adapters[Adapter registry]
    adapters --> github[GitHub adapter]
    github --> ghapi[(GitHub REST API)]
    services --> policy[Policy engine - pure Python]
    services --> models[SQLAlchemy models]
    models --> db[(PostgreSQL / SQLite in tests)]
    services --> audit[Audit service - hash chain]
    audit --> models
```

## Layers

| Layer | Package | Rules |
| --- | --- | --- |
| HTTP | `app/api`, `app/schemas`, `app/main.py` | Validation, auth context, error mapping. No business rules. |
| Services | `app/services` | Business logic, transactions, audit events. Framework-free. |
| Domain | `app/domain/enums.py` | Shared enums and role ranks. |
| Policy engine | `app/policy_engine` | Pure functions. No DB, network or web imports. |
| Adapters | `app/adapters` | One interface per source category. Isolated tests. |
| Models | `app/models` | SQLAlchemy 2 models, UUID keys, org isolation columns. |
| Worker | `app/worker` | Celery app and idempotent task wrapper. |

## Request flow: register a GitHub source

1. `POST /v1/sources` validates the body and requires the `sources:write` scope
   or role `member`+.
2. `sources.register_source` validates the URL with the GitHub adapter (https,
   host allowlist, owner/repo syntax), derives `canonical_id = github:owner/repo`
   and rejects duplicates in the same organization.
3. The source row is committed, an audit event `source.registered` is written.
4. The response `202` returns the source and a job id (the source id).
5. Background task `run_analysis_job` opens its own session and calls
   `analyze_source`:
   - fetch metadata (repository, latest commit, root listing, releases),
   - collect evidence (metadata document, license file text),
   - compute the fingerprint (default branch, commit, license id, license file
     blob SHAs),
   - detect the license from metadata and file text, detect conflicts,
   - evaluate the preliminary permission classification,
   - store a `source_versions` row and evidence rows with snapshots and hashes,
   - set `analysis_status=analyzed` and `verification_state=pending_review`,
   - write `source.analyzed` and `evidence.added` audit events.
6. Provider failures (404/private, rate limit, timeout) mark the source
   `analysis_status=failed` with a reason and write `source.analysis_failed`.
   Such sources are never placed in the review queue.

## Change detection (used now by tests, later by monitoring)

`adapter.detect_changes(previous_components, current_components)` returns a
`ChangeReport` with per-field changes and one classification:

- `MATERIAL`: license file added/removed/changed, declared license id changed,
  default branch changed.
- `COSMETIC`: new commit without license-relevant file changes.
- `NONE`: no change.
