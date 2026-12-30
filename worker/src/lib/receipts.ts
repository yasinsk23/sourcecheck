import type { Evaluation } from "./policy";

export interface ReceiptEvidence {
  license_spdx: string | null;
  license_name: string | null;
  license_evidence_url: string | null;
  permission_basis: string | null;
  permission_evidence_url: string | null;
  permission_verified_at: string | null;
  review_due_at: string | null;
  last_checked_at: string | null;
}

export interface ResourceRow {
  id: number;
  kind: string;
  canonical_key: string;
  url: string;
  title: string;
  description: string;
  license_spdx: string | null;
  license_name: string | null;
  license_evidence_url: string | null;
  permission_basis: string | null;
  permission_evidence_url: string | null;
  permission_verified_by: string | null;
  permission_verified_at: string | null;
  review_due_at: string | null;
  status: string;
  reasons_json: string;
  obligations_json: string;
  stars: number | null;
  archived: number;
  last_checked_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ReceiptRow {
  id: string;
  resource_id: number;
  version: number;
  verdict: string;
  reasons_json: string;
  obligations_json: string;
  evidence_json: string;
  digest: string;
  issued_at: string;
  expires_at: string | null;
}

export function canonicalPayload(input: {
  canonicalKey: string;
  url: string;
  version: number;
  verdict: string;
  reasons: string[];
  obligations: string[];
  evidence: ReceiptEvidence;
  issuedAt: string;
}): string {
  return JSON.stringify({
    canonical_key: input.canonicalKey,
    url: input.url,
    version: input.version,
    verdict: input.verdict,
    reasons: input.reasons,
    obligations: input.obligations,
    evidence: input.evidence,
    issued_at: input.issuedAt,
  });
}

export async function sha256Hex(text: string): Promise<string> {
  const bytes = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest))
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");
}

function parseJsonArray(value: string): string[] {
  try {
    const parsed: unknown = JSON.parse(value);
    return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
}

export function serializeReceipt(row: ReceiptRow, resource: ResourceRow) {
  return {
    id: row.id,
    resource_id: row.resource_id,
    version: row.version,
    verdict: row.verdict,
    reasons: parseJsonArray(row.reasons_json),
    obligations: parseJsonArray(row.obligations_json),
    evidence: JSON.parse(row.evidence_json) as ReceiptEvidence,
    digest: row.digest,
    issued_at: row.issued_at,
    expires_at: row.expires_at,
    resource: {
      canonical_key: resource.canonical_key,
      kind: resource.kind,
      title: resource.title,
      url: resource.url,
      description: resource.description,
      status: resource.status,
      stars: resource.stars,
      archived: Boolean(resource.archived),
    },
  };
}

export function evidenceFromResource(row: ResourceRow): ReceiptEvidence {
  return {
    license_spdx: row.license_spdx,
    license_name: row.license_name,
    license_evidence_url: row.license_evidence_url,
    permission_basis: row.permission_basis,
    permission_evidence_url: row.permission_evidence_url,
    permission_verified_at: row.permission_verified_at,
    review_due_at: row.review_due_at,
    last_checked_at: row.last_checked_at,
  };
}

export async function issueReceipt(
  db: D1Database,
  resource: ResourceRow,
  evaluation: Evaluation,
  expiresAt: string | null,
  now: Date,
): Promise<ReceiptRow> {
  const latest = await db
    .prepare("SELECT COALESCE(MAX(version), 0) AS version FROM receipts WHERE resource_id = ?")
    .bind(resource.id)
    .first<{ version: number }>();
  const version = Number(latest?.version ?? 0) + 1;
  const issuedAt = now.toISOString();
  const evidence = evidenceFromResource(resource);
  const digest = await sha256Hex(
    canonicalPayload({
      canonicalKey: resource.canonical_key,
      url: resource.url,
      version,
      verdict: evaluation.verdict,
      reasons: evaluation.reasons,
      obligations: evaluation.obligations,
      evidence,
      issuedAt,
    }),
  );
  const id = `sc_${crypto.randomUUID().replace(/-/g, "").slice(0, 20)}`;
  await db
    .prepare(
      `INSERT INTO receipts (id, resource_id, version, verdict, reasons_json, obligations_json, evidence_json, digest, issued_at, expires_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
    )
    .bind(
      id,
      resource.id,
      version,
      evaluation.verdict,
      JSON.stringify(evaluation.reasons),
      JSON.stringify(evaluation.obligations),
      JSON.stringify(evidence),
      digest,
      issuedAt,
      expiresAt,
    )
    .run();

  return {
    id,
    resource_id: resource.id,
    version,
    verdict: evaluation.verdict,
    reasons_json: JSON.stringify(evaluation.reasons),
    obligations_json: JSON.stringify(evaluation.obligations),
    evidence_json: JSON.stringify(evidence),
    digest,
    issued_at: issuedAt,
    expires_at: expiresAt,
  };
}

const BADGE_STYLES: Record<string, { label: string; color: string }> = {
  verified: { label: "verified permission", color: "#15803d" },
  needs_review: { label: "needs review", color: "#b45309" },
  restricted: { label: "restricted", color: "#b91c1c" },
  stale: { label: "evidence stale", color: "#475569" },
};

function escapeXml(text: string): string {
  return text.replace(/[<>&"']/g, (char) => {
    switch (char) {
      case "<": return "&lt;";
      case ">": return "&gt;";
      case "&": return "&amp;";
      case '"': return "&quot;";
      default: return "&apos;";
    }
  });
}

export function renderBadge(verdict: string, digest: string, labelOverride?: string): string {
  const style = BADGE_STYLES[verdict] ?? BADGE_STYLES.needs_review;
  const shortDigest = digest.slice(0, 8);
  const label = escapeXml(labelOverride ?? style.label);
  const valueWidth = Math.max(140, Math.ceil(label.length * 7.2) + 24);
  const totalWidth = 78 + valueWidth;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${totalWidth}" height="20" role="img" aria-label="SourceCheck: ${label}">
  <title>SourceCheck ${label} (${escapeXml(shortDigest)})</title>
  <rect width="${totalWidth}" height="20" rx="3" fill="#1c1917"/>
  <rect x="78" width="${valueWidth}" height="20" rx="3" fill="${style.color}"/>
  <rect x="74" width="4" height="20" fill="${style.color}"/>
  <text x="39" y="14" fill="#fafaf9" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">SourceCheck</text>
  <text x="${78 + valueWidth / 2}" y="14" fill="#ffffff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">${label}</text>
</svg>`;
}
