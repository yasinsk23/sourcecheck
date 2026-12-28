import { Hono } from "hono";
import { freshnessDays, reviewValidDays, validateAdminToken, type Env } from "./env";
import { SubmissionError, fetchGithubMetadata, parseSubmission, type ParsedSubmission } from "./lib/github";
import { enforceRateLimit, clientKey } from "./lib/rate-limit";
import { evaluateLicense, evaluatePermission, PERMISSIVE_SPDX, CONDITIONAL_SPDX, LICENSE_ALIASES, type Evaluation, type PermissionBasis } from "./lib/policy";
import { errorResponse, jsonResponse, withSecurityHeaders } from "./lib/response";
import { issueReceipt, renderBadge, serializeReceipt, type ReceiptRow, type ResourceRow } from "./lib/receipts";

type Bindings = Env;

const app = new Hono<{ Bindings: Bindings }>();

app.use("*", async (c, next) => {
  const requestId = c.req.header("X-Request-ID")?.trim() || crypto.randomUUID().slice(0, 16);
  if (c.req.method === "OPTIONS") {
    return withSecurityHeaders(new Response(null, { status: 204 }), c.env, c.req.raw, requestId);
  }
  await next();
  const response = withSecurityHeaders(c.res, c.env, c.req.raw, requestId);
  if (c.req.method === "GET" && response.status === 200 && !response.headers.has("Cache-Control")) {
    response.headers.set("Cache-Control", "public, max-age=60, stale-while-revalidate=300");
  }
  // Hono ignores middleware return values once a route handler has finalized c.res.
  c.res = response;
  return response;
});

function parseJsonArray(value: string): string[] {
  try {
    const parsed: unknown = JSON.parse(value);
    return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
}

function resourcePublic(row: ResourceRow) {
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

async function findResource(db: D1Database, canonicalKey: string): Promise<ResourceRow | null> {
  return (await db
    .prepare("SELECT * FROM resources WHERE canonical_key = ?")
    .bind(canonicalKey)
    .first<ResourceRow>()) ?? null;
}

async function logAudit(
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

async function logCheck(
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

interface CheckResult {
  resource: ResourceRow;
  receipt: ReceiptRow;
  evaluation: Evaluation;
  created: boolean;
}

/**
 * Deterministically evaluate a parsed submission, persist the resource while
 * preserving human review evidence, write a check record, and issue a receipt.
 */
async function runCheck(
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

async function requireAdmin(env: Env, request: Request): Promise<Response | null> {
  const header = request.headers.get("Authorization") ?? "";
  const token = header.startsWith("Bearer ") ? header.slice(7).trim() : null;
  if (!validateAdminToken(env, token)) {
    return errorResponse(401, "A valid administrator bearer token is required.");
  }
  return null;
}

app.get("/api/health", async (c) => {
  const counts = await c.env.DB.prepare(
    "SELECT COUNT(*) AS total, SUM(CASE WHEN status = 'published' THEN 1 ELSE 0 END) AS published FROM resources",
  ).first<{ total: number; published: number | null }>();
  return jsonResponse({
    status: "ok",
    app: "SourceCheck",
    version: c.env.APP_VERSION,
    total_resources: Number(counts?.total ?? 0),
    published_resources: Number(counts?.published ?? 0),
  });
});

app.get("/api/policy", (c) => {
  const permissive = Object.entries(PERMISSIVE_SPDX).map(([id, [name, obligation]]) => ({
    spdx_id: id,
    name,
    obligation,
  }));
  const conditional = Object.entries(CONDITIONAL_SPDX).map(([id, name]) => ({
    spdx_id: id,
    name,
  }));
  return jsonResponse({
    model: "deterministic",
    ai_in_approval: false,
    freshness_days: freshnessDays(c.env),
    review_valid_days: reviewValidDays(c.env),
    permissive_licenses: permissive,
    conditional_licenses: conditional,
    aliases: LICENSE_ALIASES,
    rules: [
      "Permissive SPDX licenses with fresh evidence receive a verified receipt.",
      "Copyleft, custom, unknown, or conflicting licenses are quarantined for human review.",
      "Proprietary markers and archived projects receive a restricted verdict.",
      "Generic URLs require a reviewer to record a permission basis, evidence URL, and review date.",
      "Evidence older than the freshness window is marked stale rather than silently trusted.",
      "Every verdict is recorded in an immutable check log and hashed into a receipt digest.",
    ],
  });
});

app.post("/api/checks", async (c) => {
  const allowed = await enforceRateLimit(
    c.env.DB,
    `check:${clientKey(c.req.raw)}`,
    20,
    60,
    c.env.RATE_LIMIT_ENABLED === "true",
  );
  if (!allowed) return errorResponse(429, "Too many checks. Please wait a minute and try again.");

  let body: Record<string, unknown>;
  try {
    body = (await c.req.json()) as Record<string, unknown>;
  } catch {
    return errorResponse(400, "Send a JSON body with an 'input' field.");
  }
  const raw = typeof body.input === "string" ? body.input : typeof body.url === "string" ? body.url : "";
  let parsed: ParsedSubmission;
  try {
    parsed = parseSubmission(raw);
  } catch (error) {
    return errorResponse(400, error instanceof SubmissionError ? error.message : "Invalid submission.");
  }
  try {
    const result = await runCheck(c.env, parsed, new Date());
    return jsonResponse(
      { resource: resourcePublic(result.resource), receipt: serializeReceipt(result.receipt, result.resource) },
      result.created ? 201 : 200,
    );
  } catch (error) {
    if (error instanceof SubmissionError) return errorResponse(502, error.message);
    throw error;
  }
});

app.get("/api/lookup", async (c) => {
  const raw = c.req.query("input") ?? "";
  let parsed: ParsedSubmission;
  try {
    parsed = parseSubmission(raw);
  } catch (error) {
    return errorResponse(400, error instanceof SubmissionError ? error.message : "Invalid input.");
  }
  const resource = await findResource(c.env.DB, parsed.canonicalKey);
  if (!resource) return errorResponse(404, "No receipt has been issued for this resource yet.");
  const receipt = await c.env.DB
    .prepare("SELECT * FROM receipts WHERE resource_id = ? ORDER BY version DESC LIMIT 1")
    .bind(resource.id)
    .first<ReceiptRow>();
  if (!receipt) return errorResponse(404, "No receipt found for this resource.");
  return jsonResponse({ resource: resourcePublic(resource), receipt: serializeReceipt(receipt, resource) });
});

app.get("/api/receipts/:id", async (c) => {
  const receipt = await c.env.DB
    .prepare("SELECT * FROM receipts WHERE id = ?")
    .bind(c.req.param("id"))
    .first<ReceiptRow>();
  if (!receipt) return errorResponse(404, "Receipt not found.");
  const resource = await c.env.DB
    .prepare("SELECT * FROM resources WHERE id = ?")
    .bind(receipt.resource_id)
    .first<ResourceRow>();
  if (!resource) return errorResponse(404, "Resource not found.");
  return jsonResponse(serializeReceipt(receipt, resource));
});

app.get("/api/receipts/:id/badge", async (c) => {
  const receipt = await c.env.DB
    .prepare("SELECT verdict, digest FROM receipts WHERE id = ?")
    .bind(c.req.param("id"))
    .first<Pick<ReceiptRow, "verdict" | "digest">>();
  if (!receipt) return errorResponse(404, "Receipt not found.");
  return new Response(renderBadge(receipt.verdict, receipt.digest), {
    headers: {
      "Content-Type": "image/svg+xml; charset=utf-8",
      "Cache-Control": "public, max-age=300",
    },
  });
});

app.get("/api/resources", async (c) => {
  const page = Math.max(1, Number(c.req.query("page") ?? 1) || 1);
  const pageSize = Math.min(50, Math.max(1, Number(c.req.query("page_size") ?? 20) || 20));
  const total = await c.env.DB.prepare("SELECT COUNT(*) AS count FROM resources WHERE status = 'published'")
    .first<{ count: number }>();
  const rows = await c.env.DB
    .prepare(
      "SELECT * FROM resources WHERE status = 'published' ORDER BY updated_at DESC LIMIT ? OFFSET ?",
    )
    .bind(pageSize, (page - 1) * pageSize)
    .all<ResourceRow>();
  return jsonResponse({
    page,
    page_size: pageSize,
    total: Number(total?.count ?? 0),
    items: rows.results.map(resourcePublic),
  });
});

app.get("/api/resources/:id", async (c) => {
  const id = Number(c.req.param("id"));
  if (!Number.isInteger(id) || id <= 0) return errorResponse(400, "Invalid resource id.");
  const resource = await c.env.DB.prepare("SELECT * FROM resources WHERE id = ?").bind(id).first<ResourceRow>();
  if (!resource) return errorResponse(404, "Resource not found.");
  const receipts = await c.env.DB
    .prepare("SELECT * FROM receipts WHERE resource_id = ? ORDER BY version DESC LIMIT 20")
    .bind(id)
    .all<ReceiptRow>();
  const checks = await c.env.DB
    .prepare("SELECT * FROM checks WHERE resource_id = ? ORDER BY checked_at DESC LIMIT 20")
    .bind(id)
    .all();
  return jsonResponse({
    resource: resourcePublic(resource),
    receipts: receipts.results.map((receipt) => serializeReceipt(receipt, resource)),
    checks: checks.results,
  });
});

app.get("/api/admin/stats", async (c) => {
  const denied = await requireAdmin(c.env, c.req.raw);
  if (denied) return denied;
  const rows = await c.env.DB.prepare(
    "SELECT status, COUNT(*) AS count FROM resources GROUP BY status",
  ).all<{ status: string; count: number }>();
  const receiptCount = await c.env.DB.prepare("SELECT COUNT(*) AS count FROM receipts").first<{ count: number }>();
  const counts: Record<string, number> = { published: 0, quarantine: 0, rejected: 0 };
  for (const row of rows.results) counts[row.status] = Number(row.count);
  return jsonResponse({
    resources: counts,
    receipts: Number(receiptCount?.count ?? 0),
  });
});

app.get("/api/admin/resources", async (c) => {
  const denied = await requireAdmin(c.env, c.req.raw);
  if (denied) return denied;
  const status = c.req.query("status") ?? "all";
  const limit = Math.min(100, Math.max(1, Number(c.req.query("limit") ?? 50) || 50));
  const sql = status === "all"
    ? "SELECT * FROM resources ORDER BY updated_at DESC LIMIT ?"
    : "SELECT * FROM resources WHERE status = ? ORDER BY updated_at DESC LIMIT ?";
  const rows = status === "all"
    ? await c.env.DB.prepare(sql).bind(limit).all<ResourceRow>()
    : await c.env.DB.prepare(sql).bind(status, limit).all<ResourceRow>();
  return jsonResponse({ items: rows.results.map(resourcePublic) });
});

app.patch("/api/admin/resources/:id/review", async (c) => {
  const denied = await requireAdmin(c.env, c.req.raw);
  if (denied) return denied;
  const id = Number(c.req.param("id"));
  if (!Number.isInteger(id) || id <= 0) return errorResponse(400, "Invalid resource id.");
  const resource = await c.env.DB.prepare("SELECT * FROM resources WHERE id = ?").bind(id).first<ResourceRow>();
  if (!resource) return errorResponse(404, "Resource not found.");

  let body: Record<string, unknown>;
  try {
    body = (await c.req.json()) as Record<string, unknown>;
  } catch {
    return errorResponse(400, "Send a JSON review body.");
  }
  const decision = typeof body.decision === "string" ? body.decision : "";
  if (!["publish", "quarantine", "reject"].includes(decision)) {
    return errorResponse(400, "decision must be publish, quarantine, or reject.");
  }
  const basis = typeof body.permission_basis === "string" ? body.permission_basis : resource.permission_basis;
  const evidenceUrl = typeof body.permission_evidence_url === "string"
    ? body.permission_evidence_url.trim()
    : resource.permission_evidence_url;
  const actor = typeof body.actor === "string" && body.actor.trim() ? body.actor.trim().slice(0, 80) : "admin";
  const now = new Date();
  const reviewDays = reviewValidDays(c.env);
  const reviewDueAt = decision === "publish"
    ? new Date(now.getTime() + reviewDays * 86_400_000).toISOString()
    : null;

  if (decision === "publish") {
    if (!["license", "explicit_permission", "public_domain"].includes(basis ?? "")) {
      return errorResponse(400, "A verified permission basis is required to publish.");
    }
    if (!evidenceUrl || !/^https:\/\//i.test(evidenceUrl)) {
      return errorResponse(400, "An HTTPS permission evidence URL is required to publish.");
    }
    if (resource.archived) {
      return errorResponse(400, "Archived projects cannot be published.");
    }
    const license = evaluateLicense(resource.license_spdx, resource.license_name);
    if (license.status === "rejected") {
      return errorResponse(400, "Proprietary or restricted terms cannot be approved.");
    }
    if (license.status === "quarantine" && basis === "license") {
      return errorResponse(400, "Unclear or copyleft licenses require explicit_permission or public_domain evidence.");
    }
  }

  const status = decision === "publish" ? "published" : decision === "reject" ? "rejected" : "quarantine";
  const verdict = decision === "publish" ? "verified" : decision === "reject" ? "restricted" : "needs_review";
  const reasons = decision === "publish"
    ? [`Permission reviewed by ${actor} on ${now.toISOString().slice(0, 10)} with recorded evidence.`]
    : [`Reviewer (${actor}) set status to ${status}.`];
  const obligations = parseJsonArray(resource.obligations_json);

  await c.env.DB
    .prepare(
      `UPDATE resources SET status = ?, reasons_json = ?, permission_basis = ?, permission_evidence_url = ?,
       permission_verified_by = ?, permission_verified_at = ?, review_due_at = ?, last_checked_at = ?,
       updated_at = ? WHERE id = ?`,
    )
    .bind(
      status,
      JSON.stringify(reasons),
      decision === "publish" ? basis : resource.permission_basis,
      decision === "publish" ? evidenceUrl : resource.permission_evidence_url,
      decision === "publish" ? actor : resource.permission_verified_by,
      decision === "publish" ? now.toISOString() : resource.permission_verified_at,
      reviewDueAt,
      now.toISOString(),
      now.toISOString(),
      id,
    )
    .run();

  await logCheck(c.env.DB, id, "manual_review", status, reasons.join(" "), evidenceUrl, now);
  await logAudit(c.env.DB, id, "review.decision", actor, {
    decision,
    basis,
    evidence_url: evidenceUrl,
    review_due_at: reviewDueAt,
  }, now);

  const updated = (await c.env.DB.prepare("SELECT * FROM resources WHERE id = ?").bind(id).first<ResourceRow>())!;
  const evaluation: Evaluation = { verdict, status, reasons, obligations };
  const receipt = await issueReceipt(
    c.env.DB,
    updated,
    evaluation,
    reviewDueAt ?? new Date(now.getTime() + freshnessDays(c.env) * 86_400_000).toISOString(),
    now,
  );
  return jsonResponse({ resource: resourcePublic(updated), receipt: serializeReceipt(receipt, updated) });
});

app.get("/api/admin/audit-logs", async (c) => {
  const denied = await requireAdmin(c.env, c.req.raw);
  if (denied) return denied;
  const limit = Math.min(100, Math.max(1, Number(c.req.query("limit") ?? 50) || 50));
  const rows = await c.env.DB
    .prepare("SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT ?")
    .bind(limit)
    .all();
  return jsonResponse({ items: rows.results });
});

/** Re-check a bounded batch of resources against upstream metadata. */
async function refreshBatch(env: Env, limit: number, now: Date): Promise<{ checked: number; changed: number }> {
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
      // Keep the last known verdict; log the skipped refresh.
      await logAudit(env.DB, row.id, "refresh.failed", "system", { canonical_key: row.canonical_key }, now);
    }
  }
  return { checked: due.results.length, changed };
}

app.post("/api/admin/refresh", async (c) => {
  const denied = await requireAdmin(c.env, c.req.raw);
  if (denied) return denied;
  const result = await refreshBatch(c.env, 20, new Date());
  return jsonResponse(result);
});

app.get("/", (c) => {
  return jsonResponse({
    name: "SourceCheck",
    version: c.env.APP_VERSION,
    description: "Deterministic permission and provenance receipts for open-source projects and linked resources.",
    endpoints: ["/api/health", "/api/policy", "/api/checks", "/api/lookup", "/api/receipts/{id}", "/api/resources"],
  });
});

export default {
  async fetch(request: Request, env: Env, _ctx: ExecutionContext): Promise<Response> {
    return app.fetch(request, env);
  },
  async scheduled(_controller: ScheduledController, env: Env, _ctx: ExecutionContext): Promise<void> {
    if (env.SCHEDULER_ENABLED !== "true") return;
    await refreshBatch(env, 20, new Date());
  },
};
