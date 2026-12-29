#!/usr/bin/env node
/**
 * SourceCheck CLI — fetch a permission receipt and verify its SHA-256 digest locally.
 *
 * Usage:
 *   sourcecheck <owner/repo|url> [--check] [--api URL] [--json]
 */

import { createHash } from "node:crypto";

export const DEFAULT_API = "https://sourcecheck-api.yasinshaiksk23.workers.dev";

export function canonicalPayload(receipt) {
  return JSON.stringify({
    canonical_key: String(receipt?.resource?.canonical_key ?? receipt?.canonical_key ?? ""),
    url: String(receipt?.resource?.url ?? receipt?.url ?? ""),
    version: Number(receipt?.version),
    verdict: String(receipt?.verdict ?? ""),
    reasons: Array.isArray(receipt?.reasons) ? receipt.reasons : [],
    obligations: Array.isArray(receipt?.obligations) ? receipt.obligations : [],
    evidence: receipt?.evidence ?? {},
    issued_at: String(receipt?.issued_at ?? ""),
  });
}

export function computeDigest(receipt) {
  return createHash("sha256").update(canonicalPayload(receipt), "utf8").digest("hex");
}

export function parseArgs(argv) {
  const flags = { api: DEFAULT_API, check: false, json: false, help: false, version: false };
  let input = "";
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (arg === "--check") flags.check = true;
    else if (arg === "--json") flags.json = true;
    else if (arg === "--help" || arg === "-h") flags.help = true;
    else if (arg === "--version" || arg === "-v") flags.version = true;
    else if (arg === "--api") flags.api = (argv[++index] || "").replace(/\/+$/, "");
    else if (arg.startsWith("--api=")) flags.api = arg.slice(6).replace(/\/+$/, "");
    else if (!arg.startsWith("-") && !input) input = arg;
    else throw new Error(`Unknown argument: ${arg}`);
  }
  return { input, ...flags };
}

const HELP = `SourceCheck — deterministic permission and provenance receipts

Usage:
  sourcecheck <owner/repo|url> [options]

Options:
  --check          Run a fresh check instead of looking up an existing receipt
  --api <url>      Override the API base (default: ${DEFAULT_API})
  --json           Print full JSON output
  -h, --help       Show this help
  -v, --version    Show version
`;

export async function run(argv, fetchImpl = globalThis.fetch) {
  const { input, api, check, json, help, version } = parseArgs(argv);
  if (help) return { exitCode: 0, output: HELP };
  if (version) return { exitCode: 0, output: "0.1.0" };
  if (!input) return { exitCode: 1, output: "Missing input. Run sourcecheck --help for usage." };

  const base = api.replace(/\/+$/, "");
  let response;
  try {
    response = check
      ? await fetchImpl(`${base}/api/checks`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ input }),
        })
      : await fetchImpl(`${base}/api/lookup?input=${encodeURIComponent(input)}`);
  } catch {
    return { exitCode: 1, output: "Could not reach the SourceCheck API." };
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    return { exitCode: 1, output: data.detail || `Request failed (${response.status}).` };
  }

  const receipt = data.receipt;
  const localDigest = computeDigest(receipt);
  const localDigestValid = localDigest === String(receipt.digest || "").toLowerCase();

  let remoteVerification = null;
  try {
    const verifyResponse = await fetchImpl(`${base}/api/verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(receipt),
    });
    if (verifyResponse.ok) remoteVerification = await verifyResponse.json();
  } catch {
    // Local digest check still stands even if /api/verify is unreachable.
  }

  const result = {
    ...data,
    local_digest: localDigest,
    local_digest_valid: localDigestValid,
    remote_verification: remoteVerification,
    badge_url: `${base}/api/receipts/${encodeURIComponent(receipt.id)}/badge`,
    receipt_url: `${base}/api/receipts/${encodeURIComponent(receipt.id)}`,
  };
  if (json) return { exitCode: 0, output: JSON.stringify(result, null, 2) };

  const lines = [
    `${data.resource.title} [${receipt.verdict}]`,
    `Receipt: ${receipt.id} (v${receipt.version})`,
    `License: ${data.resource.license_spdx || "—"}`,
    `Digest:  ${localDigestValid ? "OK (local SHA-256 match)" : "MISMATCH — do not trust this receipt"}`,
    `Latest:  ${remoteVerification ? (remoteVerification.is_latest ? "yes" : `no (current: ${remoteVerification.current_verdict})`) : "unknown"}`,
    "",
    "Reasons:",
    ...receipt.reasons.map((reason) => `  - ${reason}`),
  ];
  if (receipt.obligations.length) {
    lines.push("", "Obligations:", ...receipt.obligations.map((item) => `  - ${item}`));
  }
  lines.push("", `Badge: ${result.badge_url}`, `JSON:  ${result.receipt_url}`);
  return { exitCode: 0, output: lines.join("\n") };
}

// Run directly when invoked as a CLI binary.
if (process.argv[1] && import.meta.url === new URL(`file:///${process.argv[1].replace(/\\/g, "/")}`).href) {
  const result = await run(process.argv.slice(2));
  console.log(result.output);
  process.exitCode = result.exitCode;
}
