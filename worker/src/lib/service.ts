import type { Env } from "../env";
import { freshnessDays } from "../env";
import { fetchGithubMetadata, type ParsedSubmission } from "./github";
import { evaluateLicense, evaluatePermission, type Evaluation, type PermissionBasis } from "./policy";
import { issueReceipt, type ReceiptRow, type ResourceRow } from "./receipts";

export function parseJsonArray(value: string): string[] {
  try {
    const parsed: unknown = JSON.parse(value);
    return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
}

export function resourcePublic(row: ResourceRow) {
  return {
    id: row.id,
    kind: row.kind,
    canonical_key: row.canonical_key,
    title: row.title,
    url: row.url,
    description: row.description,
    license_spdx: row.license_spdx,
    license_name: row.license_name,
    license_evidence_url: row.license_evidence_url,
    permission_basis: row.permission_basis,
    permission_evidence_url: row.permission_evidence_url,
    review_due_at: row.review_due_at,
    status: row.status,
    reasons: parseJsonArray(row.reasons_json),
    obligations: parseJsonArray(row.obligations_json),
    stars: row.stars,
    archived: Boolean(row.archived),
    last_checked_at: row.last_checked_at,
    created_at: row.created_at,
    updated_at: row.updated_at,
  };
}

export async function findResource(db: D1Database, canonicalKey: string): Promise<ResourceRow | null> {
  return (await db
    .prepare("SELECT * FROM resources WHERE canonical_key = ?")
    .bind(canonicalKey)
    .first<ResourceRow>()) ?? null;
}

export async function logAudit(
  db: D1Database,
  resourceId: number | null,
  action: string,
  actor: string,
  detail: Record<string, unknown>,
  now: Date,
): Promise<void> {
  await db
    .prepare(
      "INSERT INTO audit_logs (resource_id, action, actor, detail_json, created_at) VALUES (?, ?, ?, ?, ?)",
    )
    .bind(resourceId, action, actor, JSON.stringify(detail), now.toISOString())
    .run();
}

export async function logCheck(
  db: D1Database,
  resourceId: number,
  checkType: string,
  status: string,
  reason: string,
  evidenceUrl: string | null,
  now: Date,
): Promise<void> {
  await db
    .prepare(
      "INSERT INTO checks (resource_id, check_type, status, reason, evidence_url, checked_at) VALUES (?, ?, ?, ?, ?, ?)",
    )
    .bind(resourceId, checkType, status, reason, evidenceUrl, now.toISOString())
    .run();
}

export interface CheckResult {
  resource: ResourceRow;
  receipt: ReceiptRow;
  evaluation: Evaluation;
  created: boolean;
}

/** Deterministically evaluate a submission, preserve human evidence, and issue a receipt. */
export async function runCheck(
  env: Env,
  parsed: ParsedSubmission,
  now: Date,
  fetchedMetadata?: Awaited<ReturnType<typeof fetchGithubMetadata>>,
): Promise<CheckResult> {
  const db = env.DB;
  const existing = await findResource(db, parsed.canonicalKey);
  const metadata = parsed.kind === "github_repo"
    ? (fetchedMetadata ?? await fetchGithubMetadata(env, parsed.owner!, parsed.repo!))
    : null;

  const license = evaluateLicense(
    metadata?.spdxId ?? existing?.license_spdx ?? null,
    metadata?.licenseName ?? existing?.license_name ?? null,
    false,
  );
  const evaluation = evaluatePermission({
    kind: parsed.kind,
    license,
    permissionBasis: (existing?.permission_basis as PermissionBasis | null) ?? null,
    permissionEvidenceUrl: existing?.permission_evidence_url ?? null,
    permissionVerifiedAt: existing?.permission_verified_at ?? null,
    reviewDueAt: existing?.review_due_at ?? null,
    archived: metadata ? metadata.archived : Boolean(existing?.archived),
    lastCheckedAt: now.toISOString(),
    now,
    freshnessDays: freshnessDays(env),
  });

  const url = metadata?.htmlUrl ?? parsed.url;
  const title = parsed.title;
  const description = metadata ? metadata.description : existing?.description ?? "";
  const licenseEvidenceUrl = metadata?.licenseEvidenceUrl ?? existing?.license_evidence_url ?? null;
  const stars = metadata ? metadata.stars : existing?.stars ?? null;
  const archived = metadata ? (metadata.archived ? 1 : 0) : existing?.archived ?? 0;
  const created = !existing;
  const expiresAt = evaluation.verdict === "verified" && existing?.review_due_at
    ? existing.review_due_at
    : new Date(now.getTime() + freshnessDays(env) * 86_400_000).toISOString();

  let resourceId: number;
  if (existing) {
    resourceId = existing.id;
    await db
      .prepare(
        `UPDATE resources SET url = ?, title = ?, description = ?, license_spdx = ?, license_name = ?,
         license_evidence_url = ?, status = ?, reasons_json = ?, obligations_json = ?, stars = ?,
         archived = ?, last_checked_at = ?, updated_at = ? WHERE id = ?`,
      )
      .bind(
        url,
        title,
        description,
        license.spdx_id,
        license.license_name,
        licenseEvidenceUrl,
        evaluation.status,
        JSON.stringify(evaluation.reasons),
        JSON.stringify(evaluation.obligations),
        stars,
        archived,
        now.toISOString(),
        now.toISOString(),
        resourceId,
      )
      .run();
  } else {
    const inserted = await db
      .prepare(
        `INSERT INTO resources (kind, canonical_key, url, title, description, license_spdx, license_name,
         license_evidence_url, status, reasons_json, obligations_json, stars, archived, last_checked_at,
         created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id`,
      )
      .bind(
        parsed.kind,
        parsed.canonicalKey,
        url,
        title,
        description,
        license.spdx_id,
        license.license_name,
        licenseEvidenceUrl,
        evaluation.status,
        JSON.stringify(evaluation.reasons),
        JSON.stringify(evaluation.obligations),
        stars,
        archived,
        now.toISOString(),
        now.toISOString(),
        now.toISOString(),
      )
      .first<{ id: number }>();
    resourceId = Number(inserted?.id);
  }

  if (existing && existing.license_spdx !== license.spdx_id) {
    await logAudit(db, resourceId, "license.changed", "system", {
      canonical_key: parsed.canonicalKey,
      from: existing.license_spdx,
      to: license.spdx_id,
    }, now);
  }
  if (existing && Boolean(existing.archived) !== Boolean(archived)) {
    await logAudit(db, resourceId, "archived.changed", "system", {
      canonical_key: parsed.canonicalKey,
      from: Boolean(existing.archived),
      to: Boolean(archived),
    }, now);
  }

  await logCheck(
    db,
    resourceId,
    "submission",
    evaluation.status,
    evaluation.reasons.join(" "),
    licenseEvidenceUrl,
    now,
  );
  await logAudit(db, resourceId, created ? "resource.created" : "resource.checked", "public", {
    verdict: evaluation.verdict,
    status: evaluation.status,
    canonical_key: parsed.canonicalKey,
    license_spdx: license.spdx_id,
  }, now);

  const updated = await db
    .prepare("SELECT * FROM resources WHERE id = ?")
    .bind(resourceId)
    .first<ResourceRow>();
  const resource = updated!;
  const receipt = await issueReceipt(db, resource, evaluation, expiresAt, now);
  return { resource, receipt, evaluation, created };
}

/** Re-check a bounded batch of due GitHub repositories against upstream metadata. */
export async function refreshBatch(env: Env, limit: number, now: Date): Promise<{ checked: number; changed: number }> {
  const batchLimit = Math.min(20, Math.max(1, limit));
  const threshold = new Date(now.getTime() - freshnessDays(env) * 86_400_000).toISOString();
  const due = await env.DB
    .prepare(
      "SELECT * FROM resources WHERE kind = 'github_repo' AND (last_checked_at IS NULL OR last_checked_at < ?) ORDER BY last_checked_at ASC LIMIT ?",
    )
    .bind(threshold, batchLimit)
    .all<ResourceRow>();

  let changed = 0;
  for (const row of due.results) {
    const [owner, repo] = row.canonical_key.replace(/^github:/, "").split("/");
    if (!owner || !repo) continue;
    try {
      const metadata = await fetchGithubMetadata(env, owner, repo);
      const before = `${row.status}|${row.license_spdx}|${row.archived}`;
      const result = await runCheck(
        env,
        {
          kind: "github_repo",
          canonicalKey: row.canonical_key,
          url: row.url,
          title: row.title,
          owner,
          repo,
        },
        now,
        metadata,
      );
      const after = `${result.resource.status}|${result.resource.license_spdx}|${result.resource.archived}`;
      if (before !== after) changed += 1;
    } catch {
      await logAudit(env.DB, row.id, "refresh.failed", "system", { canonical_key: row.canonical_key }, now);
    }
  }
  return { checked: due.results.length, changed };
}

export interface ReviewInput {
  decision: "publish" | "quarantine" | "reject";
  permissionBasis?: string | null;
  permissionEvidenceUrl?: string | null;
  actor?: string;
  now?: Date;
}

export class ReviewError extends Error {}

/** Apply a human permission review with deterministic safety gates. */
export async function reviewResource(
  env: Env,
  id: number,
  input: ReviewInput,
): Promise<{ resource: ResourceRow; receipt: ReceiptRow }> {
  const db = env.DB;
  const resource = await db.prepare("SELECT * FROM resources WHERE id = ?").bind(id).first<ResourceRow>();
  if (!resource) throw new ReviewError("Resource not found.");

  const basis = input.permissionBasis ?? resource.permission_basis;
  const evidenceUrl = input.permissionEvidenceUrl?.trim() ?? resource.permission_evidence_url;
  const actor = input.actor?.trim().slice(0, 80) || "admin";
  const now = input.now ?? new Date();
  const reviewDays = Number(env.REVIEW_VALID_DAYS ?? 365) || 365;
  const reviewDueAt = input.decision === "publish"
    ? new Date(now.getTime() + reviewDays * 86_400_000).toISOString()
    : null;

  if (input.decision === "publish") {
    if (!basis || !["license", "explicit_permission", "public_domain"].includes(basis)) {
      throw new ReviewError("A verified permission basis is required to publish.");
    }
    if (!evidenceUrl || !/^https:\/\//i.test(evidenceUrl)) {
      throw new ReviewError("An HTTPS permission evidence URL is required to publish.");
    }
    if (resource.archived) throw new ReviewError("Archived projects cannot be published.");
    const license = evaluateLicense(resource.license_spdx, resource.license_name);
    if (license.status === "rejected") {
      throw new ReviewError("Proprietary or restricted terms cannot be approved.");
    }
    if (license.status === "quarantine" && basis === "license") {
      throw new ReviewError("Unclear or copyleft licenses require explicit_permission or public_domain evidence.");
    }
  }

  const status = input.decision === "publish" ? "published" : input.decision === "reject" ? "rejected" : "quarantine";
  const verdict = input.decision === "publish" ? "verified" : input.decision === "reject" ? "restricted" : "needs_review";
  const reasons = input.decision === "publish"
    ? [`Permission reviewed by ${actor} on ${now.toISOString().slice(0, 10)} with recorded evidence.`]
    : [`Reviewer (${actor}) set status to ${status}.`];
  const obligations = parseJsonArray(resource.obligations_json);

  await db
    .prepare(
      `UPDATE resources SET status = ?, reasons_json = ?, permission_basis = ?, permission_evidence_url = ?,
       permission_verified_by = ?, permission_verified_at = ?, review_due_at = ?, last_checked_at = ?,
       updated_at = ? WHERE id = ?`,
    )
    .bind(
      status,
      JSON.stringify(reasons),
      input.decision === "publish" ? basis : resource.permission_basis,
      input.decision === "publish" ? evidenceUrl : resource.permission_evidence_url,
      input.decision === "publish" ? actor : resource.permission_verified_by,
      input.decision === "publish" ? now.toISOString() : resource.permission_verified_at,
      reviewDueAt,
      now.toISOString(),
      now.toISOString(),
      id,
    )
    .run();

  await logCheck(db, id, "manual_review", status, reasons.join(" "), evidenceUrl, now);
  await logAudit(db, id, "review.decision", actor, {
    decision: input.decision,
    basis,
    evidence_url: evidenceUrl,
    review_due_at: reviewDueAt,
  }, now);

  const updated = (await db.prepare("SELECT * FROM resources WHERE id = ?").bind(id).first<ResourceRow>())!;
  const evaluation: Evaluation = { verdict, status, reasons, obligations };
  const receipt = await issueReceipt(
    db,
    updated,
    evaluation,
    reviewDueAt ?? new Date(now.getTime() + freshnessDays(env) * 86_400_000).toISOString(),
    now,
  );
  return { resource: updated, receipt };
}
