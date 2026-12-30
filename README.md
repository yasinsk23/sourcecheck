# SourceCheck

[![CI](https://github.com/yasinsk23/sourcecheck/actions/workflows/ci.yml/badge.svg)](https://github.com/yasinsk23/sourcecheck/actions/workflows/ci.yml)
[![Deploy Worker](https://github.com/yasinsk23/sourcecheck/actions/workflows/deploy.yml/badge.svg)](https://github.com/yasinsk23/sourcecheck/actions/workflows/deploy.yml)
[![Live app](https://img.shields.io/badge/live-app-e04a70)](https://sourcecheck-76c.pages.dev)
[![API](https://img.shields.io/badge/live-API-15803d)](https://sourcecheck-api.yasinshaiksk23.workers.dev/api/health)

**Deterministic permission and provenance receipts for open-source projects and linked resources.**

**Live app: <https://sourcecheck-76c.pages.dev>**  
**Live API: <https://sourcecheck-api.yasinshaiksk23.workers.dev>**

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

Milestone 7 — Worker API + D1, deterministic policy, receipts and SVG badges with `/api/verify` and digest-pinned staleness detection, license/archive change audit events, public trust queue, admin review endpoints, authenticated MCP server (including `get_license_changes`), cron freshness refresh, a React web app in FreeVault's dark burgundy + glass design (dark/light theme; Check, Receipt, Directory, Review queue, Admin console), SEO metadata, a zero-dependency verification CLI, 40 verified starter receipts plus 6 quarantine examples, and automated GitHub → Cloudflare deploys.

## API overview

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Service and catalog status |
| `GET` | `/api/policy` | License allowlist, rules, and freshness settings |
| `POST` | `/api/checks` | Submit `{"input": "owner/repo"}` or `{"input": "https://..."}`; returns resource + receipt |
| `GET` | `/api/lookup?input=...` | Read the latest receipt for a submission without issuing a new one |
| `GET` | `/api/receipts/{id}` | Public receipt with reasons, obligations, evidence, and digest |
| `GET` | `/api/receipts/{id}/badge` | Embeddable SVG status badge (add `?digest=<sha256>` to flag staleness when the receipt changes) |
| `POST` | `/api/verify` | Verify a receipt digest and compare with the current verdict |
| `GET` | `/api/queue` | Public trust queue of quarantined items (no private evidence) |
| `GET` | `/api/resources` | Published resources (paginated) |
| `GET` | `/api/resources/{id}` | Resource with receipt history and check log |
| `GET` | `/api/admin/stats` | Resource and receipt counts (bearer token) |
| `GET` | `/api/admin/resources` | All resources including quarantine (bearer token) |
| `PATCH` | `/api/admin/resources/{id}/review` | Record human permission review and decision (bearer token) |
| `POST` | `/api/admin/refresh` | Re-check a batch of up to 20 due GitHub repos (bearer token) |
| `GET` | `/api/admin/audit-logs` | Audit trail (bearer token) |

Admin endpoints require `Authorization: Bearer <ADMIN_API_TOKEN>`. In production the documented local token `sourcecheck-local-admin` is rejected; set a real Worker secret.

## Verification MCP

A stateless Streamable HTTP MCP server is mounted at `/mcp` and protected by the same administrator bearer token (separate rate-limit bucket). Browser origins are restricted to `sourcecheck-76c.pages.dev` and localhost; origin-less MCP clients work normally.

| Tool | Purpose |
| --- | --- |
| `get_status` | Resource counts, receipts, stale evidence, and expired reviews |
| `get_receipt` | Inspect a receipt by id with its digest and check history |
| `get_resource` | Look up a resource by id or submission input with its latest receipt |
| `list_review_queue` | List quarantined/rejected resources with plain-language reasons |
| `check_submission` | Run the deterministic policy on an input and issue a receipt |
| `review_resource` | Record a human permission decision with HTTPS evidence |
| `refresh_due` | Re-check up to 20 due GitHub repositories |
| `get_audit_logs` | Recent submissions, reviews, and refresh events |
| `get_license_changes` | Recent license or archive-state changes detected by re-checks, with old and new values |

Client configuration (the client must support an `Authorization` header):

```json
{
  "mcpServers": {
    "sourcecheck": {
      "type": "http",
      "url": "https://sourcecheck-api.yasinshaiksk23.workers.dev/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_ADMIN_API_TOKEN"
      }
    }
  }
}
```

All approvals remain deterministic; MCP tools can only supply evidence, run checks, and advance safe batches.

## License-change alerts and pinned badges

Every re-check compares the fresh license SPDX and archive state with the stored values. Any change is written to `audit_logs` as a `license.changed` or `archived.changed` event with the old and new values (also visible in `/api/admin/audit-logs` and the MCP `get_license_changes` tool), and a new receipt version is issued with the updated verdict.

Badges can be pinned to a specific receipt digest:

```html
<img src="https://sourcecheck-api.yasinshaiksk23.workers.dev/api/receipts/RECEIPT_ID/badge?digest=RECEIPT_DIGEST" alt="SourceCheck pinned badge" />
```

If the resource later receives a different receipt, the pinned badge renders as **pinned digest outdated** instead of silently changing. The receipt page offers a copyable pinned snippet for each receipt.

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

In a second terminal, start the React frontend:

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api` to the local Worker. For production builds set `VITE_API_URL=https://sourcecheck-api.yasinshaiksk23.workers.dev`.

## Deploy to Cloudflare

Worker and D1:

```powershell
cd worker
npm run db:migrate:remote
npx wrangler secret put ADMIN_API_TOKEN
npx wrangler secret put GITHUB_TOKEN   # optional, raises GitHub API rate limit
npm run deploy
```

`worker/wrangler.jsonc` already contains the `sourcecheck-db` binding and `database_id`.

Frontend on Cloudflare Pages is connected to `yasinsk23/sourcecheck` (production branch `main`, root directory `frontend`, build `npm run build`, output `dist`, env `VITE_API_URL=https://sourcecheck-api.yasinshaiksk23.workers.dev`), so pushes to `main` deploy automatically. Direct upload is still available:

```powershell
cd frontend
npm run build
npx wrangler pages deploy dist --project-name sourcecheck --branch main --force
```

### Automated Worker deploys

`.github/workflows/deploy.yml` runs typecheck/tests, applies D1 migrations, and deploys the Worker on every push to `main`. Add two GitHub repository secrets first:

- `CLOUDFLARE_API_TOKEN` — token with Workers Scripts:Edit and D1:Edit permissions for account `a652b92d821a85896ce7c54b077abf3a`
- `CLOUDFLARE_ACCOUNT_ID` — `a652b92d821a85896ce7c54b077abf3a`

Worker secrets (`ADMIN_API_TOKEN`, `GITHUB_TOKEN`) are managed separately with `npx wrangler secret put` and are never stored in GitHub.

## Seeding the starter directory

`worker/seed/curated.json` lists 40 permissive GitHub repositories checked by real SPDX evidence; `worker/seed/curated_review.json` lists 6 uncertain/copyleft examples for the admin review queue. The seed script runs each entry through the normal `/api/checks` endpoint (so no receipt is fabricated) and skips previously verified entries on re-runs:

```powershell
cd worker
node scripts/seed-directory.mjs --api https://sourcecheck-api.yasinshaiksk23.workers.dev
node scripts/seed-directory.mjs --api https://sourcecheck-api.yasinshaiksk23.workers.dev --file seed/curated_review.json
```

Set `GITHUB_TOKEN` as a Worker secret first to stay inside GitHub's API rate limit.

## Verification CLI

`cli/` ships a zero-dependency Node CLI (`sourcecheck-cli`) that fetches a receipt and recomputes its canonical SHA-256 digest locally:

```powershell
cd cli
node src/index.mjs facebook/react
node src/index.mjs https://example.org/assets/font.woff2 --check --json
```

It reports whether the local digest matches, whether the receipt is still current (`/api/verify`), the plain-language reasons and obligations, and the badge/JSON URLs. Run `npm test` in `cli/` for its local mock-server test suite.

## Design system

The visual language (midnight aurora dark theme, sky-to-cream light theme, liquid glass surfaces, Sora + Geist + JetBrains Mono typography, asymmetric layouts, and Astryx-aligned motion tokens) is documented in [`.stitch/DESIGN.md`](.stitch/DESIGN.md). It is Stitch-compatible, so screens can be generated or refined in Google Stitch from the same source of truth.

## Tests

Worker integration tests run in `@cloudflare/vitest-pool-workers` against a migrated local D1 database with GitHub API responses stubbed:

```powershell
cd worker
npm run typecheck
npm test
```

Frontend tests use Vitest + Testing Library:

```powershell
cd frontend
npm test
npm run build
```

All three suites (Worker, frontend, CLI) run automatically in GitHub Actions on pushes to `main` and pull requests.
