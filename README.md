# SourceCheck

**Deterministic permission and provenance receipts for open-source projects and linked resources.**

SourceCheck answers one question plainly: *"Am I allowed to use, embed, or redistribute this thing, and is the evidence still fresh?"* It is the generalized version of the trust pipeline behind [FreeVault](https://github.com/yasinsk23/freevault) (license evidence and redistribution policy) and [OpenStream](https://github.com/yasinsk23/openstream) (source provenance, human permission review, expiry, and stream health).

Every decision is made by code, not a model. Unclear or conditional cases are quarantined with a plain-language reason, and every verdict produces a hashed, versioned receipt with an embeddable SVG badge.

## How a verdict works

1. **Normalize** the license identifier (GitHub legacy IDs map to canonical SPDX IDs).
2. **Classify** the license:
   - Permissive SPDX allowlist (MIT, Apache-2.0, BSD, ISC, CC0-1.0, Unlicense, MPL-2.0, EPL-2.0, and others) → eligible for a `verified` receipt with stated obligations.
   - Copyleft (GPL/AGPL/LGPL), custom, unknown, or conflicting evidence → `needs_review` (quarantined).
   - Proprietary markers or archived repositories → `restricted` (rejected).
3. **Check provenance**: GitHub repositories are checked against the live GitHub API for license, archive state, description, and stars. Generic URLs always require a human reviewer to record a permission basis, HTTPS evidence link, and review date before publication.
4. **Check freshness**: evidence older than `FRESHNESS_DAYS` (default 7) is marked `stale`, and expired permission reviews (`REVIEW_VALID_DAYS`, default 365) return to `needs_review`. Automated checks never erase human-recorded evidence.
5. **Issue a receipt**: a versioned JSON receipt with reasons, obligations, evidence links, and a SHA-256 digest over its canonical payload, plus an SVG badge.

## Current status

Milestone 1 — Worker API, D1 schema, deterministic policy, receipts and badges, admin review endpoints, cron freshness refresh, and integration tests. A React web app is next.

## API overview

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Service and catalog status |
| `GET` | `/api/policy` | License allowlist, rules, and freshness settings |
| `POST` | `/api/checks` | Submit `{"input": "owner/repo"}` or `{"input": "https://..."}`; returns resource + receipt |
| `GET` | `/api/lookup?input=...` | Read the latest receipt for a submission without issuing a new one |
| `GET` | `/api/receipts/{id}` | Public receipt with reasons, obligations, evidence, and digest |
| `GET` | `/api/receipts/{id}/badge` | Embeddable SVG status badge |
| `GET` | `/api/resources` | Published resources (paginated) |
| `GET` | `/api/resources/{id}` | Resource with receipt history and check log |
| `GET` | `/api/admin/stats` | Resource and receipt counts (bearer token) |
| `GET` | `/api/admin/resources` | All resources including quarantine (bearer token) |
| `PATCH` | `/api/admin/resources/{id}/review` | Record human permission review and decision (bearer token) |
| `POST` | `/api/admin/refresh` | Re-check a batch of up to 20 due GitHub repos (bearer token) |
| `GET` | `/api/admin/audit-logs` | Audit trail (bearer token) |

Admin endpoints require `Authorization: Bearer <ADMIN_API_TOKEN>`. In production the documented local token `sourcecheck-local-admin` is rejected; set a real Worker secret.

## Local development

```powershell
cd worker
npm install
npm run db:migrate:local
npm run typecheck
npm test
npm run dev
```

The Worker listens on `http://127.0.0.1:8787`. Set `ADMIN_API_TOKEN=sourcecheck-local-admin` in `worker/.dev.vars` for local admin review.

## Deploy to Cloudflare

```powershell
cd worker
npm run db:migrate:remote
npx wrangler secret put ADMIN_API_TOKEN
npx wrangler secret put GITHUB_TOKEN   # optional, raises GitHub API rate limit
npm run deploy
```

Add a `database_id` for `sourcecheck-db` to `worker/wrangler.jsonc` after creating the D1 database with `npx wrangler d1 create sourcecheck-db`.

## Tests

```powershell
cd worker
npm run typecheck
npm test
```

Integration tests run in `@cloudflare/vitest-pool-workers` against a migrated local D1 database with GitHub API responses stubbed.
