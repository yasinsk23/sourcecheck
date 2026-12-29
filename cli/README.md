# sourcecheck-cli

Verify [SourceCheck](https://sourcecheck-76c.pages.dev) permission receipts from the terminal. Zero dependencies, Node 20+.

## Usage

```powershell
npx sourcecheck-cli octocat/Hello-World
npx sourcecheck-cli https://example.org/assets/font.woff2 --check
npx sourcecheck-cli facebook/react --json
```

The CLI fetches the latest receipt (or runs a fresh check with `--check`), recomputes the canonical SHA-256 digest locally, compares it with the issued digest, checks `/api/verify` for the current verdict, and prints reasons, obligations, and badge/JSON links.

Options:

| Flag | Purpose |
| --- | --- |
| `--check` | Run a fresh deterministic check instead of looking up an existing receipt |
| `--api <url>` | Override the API base |
| `--json` | Emit machine-readable JSON including `local_digest_valid` |
| `-h, --help` | Show help |
| `-v, --version` | Show version |

## Local development

```powershell
npm test
node src/index.mjs --help
```
