/**
 * Seed the SourceCheck directory from a curated list of permissive GitHub repos.
 *
 * Every entry is checked through the normal deterministic /api/checks endpoint,
 * so no receipt is fabricated and GitHub evidence is fetched live.
 *
 * Usage:
 *   node scripts/seed-directory.mjs [--api http://127.0.0.1:8787] [--file seed/curated.json] [--dry-run] [--force]
 *
 * Existing receipts are skipped by default (via /api/lookup) so re-runs stay
 * inside the public check rate limit; pass --force to re-check everything.
 */

import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const args = process.argv.slice(2);
const apiIndex = args.indexOf("--api");
const apiBase = (
  apiIndex >= 0
    ? args[apiIndex + 1]
    : process.env.SOURCECHECK_API_URL || "https://sourcecheck-api.yasinshaiksk23.workers.dev"
).replace(/\/+$/, "");
const dryRun = args.includes("--dry-run");
const force = args.includes("--force");
const fileIndex = args.indexOf("--file");
const seedFile = path.resolve(root, fileIndex >= 0 ? args[fileIndex + 1] : "seed/curated.json");

const entries = JSON.parse(await readFile(seedFile, "utf8"));
const summary = { verified: 0, needs_review: 0, restricted: 0, errors: 0, skipped: 0 };

async function checkOne(input) {
  if (dryRun) {
    console.log(`[dry-run] ${input}`);
    return;
  }
  if (!force) {
    const existing = await fetch(`${apiBase}/api/lookup?input=${encodeURIComponent(input)}`);
    if (existing.ok) {
      const data = await existing.json();
      if (data.receipt?.verdict === "verified") {
        summary.skipped += 1;
        return;
      }
    }
  }
  let response;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    response = await fetch(`${apiBase}/api/checks`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ input }),
    });
    if (response.status !== 429 || attempt === 2) break;
    const waitSeconds = Number(response.headers.get("Retry-After") || 60);
    console.warn(`Rate limited; waiting ${waitSeconds}s before retrying ${input}...`);
    await new Promise((resolve) => setTimeout(resolve, waitSeconds * 1000));
  }
  const data = await response.json();
  if (!response.ok) {
    summary.errors += 1;
    console.warn(`! ${input}: ${data.detail || response.status}`);
    return;
  }
  const verdict = data.receipt?.verdict || "unknown";
  if (verdict in summary) summary[verdict] += 1;
  console.log(
    `${input.padEnd(32)} ${verdict.padEnd(14)} ${String(data.resource?.license_spdx || "—").padEnd(18)} ${data.receipt?.id || ""}`,
  );
}

const concurrency = 4;
for (let index = 0; index < entries.length; index += concurrency) {
  await Promise.all(entries.slice(index, index + concurrency).map(checkOne));
}

console.log(dryRun ? `Would check ${entries.length} repositories.` : JSON.stringify(summary, null, 2));
