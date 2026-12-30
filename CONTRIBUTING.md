# Contributing to SourceCheck

Thanks for helping improve SourceCheck. Keep changes small, deterministic, and covered by tests.

## Development setup

```powershell
# Worker API + D1
cd worker
npm install
npm run db:migrate:local
npm run typecheck
npm test

# Frontend
cd ../frontend
npm install
npm test
npm run build

# CLI
cd ../cli
npm test
```

For local admin/MCP calls, create `worker/.dev.vars` containing `ADMIN_API_TOKEN=sourcecheck-local-admin` (never commit `.dev.vars` or real secrets).

## Ground rules

- **No fabricated receipts.** Seed data and demo entries must come from real `/api/checks` runs against live upstream metadata.
- **Policy changes are code changes.** License allowlists and verdict rules live in `worker/src/lib/policy.ts`; include a test for any new rule.
- **Receipts are append-only.** Never edit an issued receipt in place; record a new version with a new digest.
- **Plain-language reasons.** Every verdict should explain itself without jargon, and quarantined items must remain visible on the public queue without leaking private evidence.
- **Secrets stay out of git.** Use `wrangler secret put` for `ADMIN_API_TOKEN` and `GITHUB_TOKEN`.

## Pull requests

1. Open an issue or describe the problem in the PR.
2. Run the Worker, frontend, and CLI test suites locally.
3. Keep commits focused and update `README.md` when API or CLI behavior changes.

CI runs all three suites automatically on pushes and pull requests.
