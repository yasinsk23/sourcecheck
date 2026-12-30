# Security Policy

## Reporting a vulnerability

Please report suspected vulnerabilities privately through GitHub's **Security → Report a vulnerability** advisory form on <https://github.com/yasinsk23/sourcecheck> rather than opening a public issue. Include the affected endpoint or page, reproduction steps, and impact. You can expect an initial response within a few days.

## Scope and design notes

- **Admin and MCP endpoints** require `Authorization: Bearer <ADMIN_API_TOKEN>`. The local development token (`sourcecheck-local-admin`) is rejected in production. Rotate the token with `npx wrangler secret put ADMIN_API_TOKEN`.
- **Private review evidence** (permission evidence URLs, reviewers) is never returned by public endpoints such as `/api/queue`, `/api/resources`, or receipt JSON.
- **Receipts are tamper-evident.** `/api/verify` and the CLI recompute the canonical SHA-256 digest; a changed verdict, reason, or evidence record invalidates the digest.
- **Badges** XML-escape untrusted verdict text, but embedders should treat receipt JSON as the source of truth.
- **Secrets** (`ADMIN_API_TOKEN`, `GITHUB_TOKEN`, Cloudflare tokens) are never stored in git; manage Worker secrets with Wrangler and GitHub deployment secrets through repository settings.

Out of scope: findings that require access to an already-compromised admin token or Cloudflare/GitHub account, and missing hardening headers with no demonstrated impact.
