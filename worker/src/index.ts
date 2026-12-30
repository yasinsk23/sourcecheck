import { Hono } from "hono";
import { freshnessDays, validateAdminToken, type Env } from "./env";
import { PERMISSIVE_SPDX, CONDITIONAL_SPDX, LICENSE_ALIASES } from "./lib/policy";
import { SubmissionError, parseSubmission } from "./lib/github";
import { enforceRateLimit, clientKey } from "./lib/rate-limit";
import { errorResponse, jsonResponse, withSecurityHeaders } from "./lib/response";
import {
  canonicalPayload,
  renderBadge,
  serializeReceipt,
  sha256Hex,
  type ReceiptEvidence,
  type ReceiptRow,
  type ResourceRow,
} from "./lib/receipts";
import {
  findResource,
  refreshBatch,
  resourcePublic,
  reviewResource,
  ReviewError,
  runCheck,
} from "./lib/service";
import { createSourceCheckMcpHandler } from "./mcp";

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
    review_valid_days: Number(c.env.REVIEW_VALID_DAYS ?? 365),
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
  if (!allowed) return errorResponse(429, "Too many checks. Please wait a minute and try again.", undefined, 60);

  let body: Record<string, unknown>;
  try {
    body = (await c.req.json()) as Record<string, unknown>;
  } catch {
    return errorResponse(400, "Send a JSON body with an 'input' field.");
  }
  const raw = typeof body.input === "string" ? body.input : typeof body.url === "string" ? body.url : "";
  let parsed;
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
  let parsed;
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
  return jsonResponse({
    resource: resourcePublic(resource),
    receipt: serializeReceipt(receipt, resource),
    latest_receipt_id: receipt.id,
  });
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
  const pinned = c.req.query("digest")?.trim().toLowerCase();
  const pinnedMismatch = Boolean(pinned && pinned !== receipt.digest.toLowerCase());
  const svg = pinnedMismatch
    ? renderBadge("stale", receipt.digest, "pinned digest outdated")
    : renderBadge(receipt.verdict, receipt.digest);
  return new Response(svg, {
    headers: {
      "Content-Type": "image/svg+xml; charset=utf-8",
      "Cache-Control": pinned ? "public, max-age=60" : "public, max-age=300",
    },
  });
});

/** Public trust queue: quarantined items and plain-language reasons, without private evidence. */
app.get("/api/queue", async (c) => {
  const limit = Math.min(50, Math.max(1, Number(c.req.query("limit") ?? 25) || 25));
  const rows = await c.env.DB
    .prepare(
      "SELECT * FROM resources WHERE status = 'quarantine' ORDER BY updated_at DESC LIMIT ?",
    )
    .bind(limit)
    .all<ResourceRow>();
  return jsonResponse({
    count: rows.results.length,
    items: rows.results.map((row) => ({
      title: row.title,
      url: row.url,
      kind: row.kind,
      license_spdx: row.license_spdx,
      license_evidence_url: row.license_evidence_url,
      reasons: JSON.parse(row.reasons_json || "[]"),
      last_checked_at: row.last_checked_at,
    })),
  });
});

/** Verify a receipt's canonical digest and compare it with the current verdict. */
app.post("/api/verify", async (c) => {
  let body: Record<string, unknown>;
  try {
    body = (await c.req.json()) as Record<string, unknown>;
  } catch {
    return errorResponse(400, "Send JSON with a receipt 'id' and 'digest'.");
  }
  const id = typeof body.id === "string" ? body.id.trim() : "";
  if (!id) return errorResponse(400, "Provide a receipt 'id'.");
  const stored = await c.env.DB
    .prepare("SELECT * FROM receipts WHERE id = ?")
    .bind(id)
    .first<ReceiptRow>();
  if (!stored) return errorResponse(404, "Receipt not found.");

  const latest = await c.env.DB
    .prepare("SELECT * FROM receipts WHERE resource_id = ? ORDER BY version DESC LIMIT 1")
    .bind(stored.resource_id)
    .first<ReceiptRow>();

  const submittedDigest = typeof body.digest === "string" ? body.digest.trim().toLowerCase() : "";
  let recomputedDigest: string | null = null;
  let payloadUntampered: boolean | null = null;

  const submittedReceipt =
    body.receipt && typeof body.receipt === "object"
      ? (body.receipt as Record<string, unknown>)
      : body.resource && typeof body.resource === "object"
        ? body
        : null;
  if (submittedReceipt) {
    const submitted = submittedReceipt;
    const resource = (submitted.resource ?? {}) as Record<string, unknown>;
    const stringList = (value: unknown): string[] =>
      Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
    const submittedEvidence = (submitted.evidence ?? {}) as ReceiptEvidence;
    recomputedDigest = await sha256Hex(
      canonicalPayload({
        canonicalKey: String(resource.canonical_key ?? ""),
        url: String(resource.url ?? ""),
        version: Number(submitted.version),
        verdict: String(submitted.verdict ?? ""),
        reasons: stringList(submitted.reasons),
        obligations: stringList(submitted.obligations),
        evidence: submittedEvidence,
        issuedAt: String(submitted.issued_at ?? ""),
      }),
    );
    payloadUntampered = recomputedDigest === String(submitted.digest ?? "").toLowerCase();
  }

  const digestMatches = submittedDigest ? submittedDigest === stored.digest : payloadUntampered === true;
  return jsonResponse({
    valid: payloadUntampered === null ? digestMatches : digestMatches && payloadUntampered,
    digest_matches: digestMatches,
    payload_untampered: payloadUntampered,
    receipt_id: stored.id,
    stored_digest: stored.digest,
    submitted_digest: submittedDigest || null,
    recomputed_digest: recomputedDigest,
    current_verdict: latest?.verdict ?? stored.verdict,
    current_digest: latest?.digest ?? stored.digest,
    is_latest: latest?.id === stored.id,
  });
});

app.get("/api/resources", async (c) => {
  const page = Math.max(1, Number(c.req.query("page") ?? 1) || 1);
  const pageSize = Math.min(50, Math.max(1, Number(c.req.query("page_size") ?? 20) || 20));
  const total = await c.env.DB.prepare("SELECT COUNT(*) AS count FROM resources WHERE status = 'published'")
    .first<{ count: number }>();
  const rows = await c.env.DB
    .prepare(
      `SELECT r.*, (SELECT id FROM receipts WHERE resource_id = r.id ORDER BY version DESC LIMIT 1) AS latest_receipt_id
       FROM resources r WHERE r.status = 'published' ORDER BY r.updated_at DESC LIMIT ? OFFSET ?`,
    )
    .bind(pageSize, (page - 1) * pageSize)
    .all<ResourceRow & { latest_receipt_id: string | null }>();
  return jsonResponse({
    page,
    page_size: pageSize,
    total: Number(total?.count ?? 0),
    items: rows.results.map((row) => ({
      ...resourcePublic(row),
      latest_receipt_id: row.latest_receipt_id,
    })),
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
  return jsonResponse({ resources: counts, receipts: Number(receiptCount?.count ?? 0) });
});

app.get("/api/admin/resources", async (c) => {
  const denied = await requireAdmin(c.env, c.req.raw);
  if (denied) return denied;
  const status = c.req.query("status") ?? "all";
  const limit = Math.min(100, Math.max(1, Number(c.req.query("limit") ?? 50) || 50));
  const sql = status === "all"
    ? `SELECT r.*, (SELECT id FROM receipts WHERE resource_id = r.id ORDER BY version DESC LIMIT 1) AS latest_receipt_id
       FROM resources r ORDER BY r.updated_at DESC LIMIT ?`
    : `SELECT r.*, (SELECT id FROM receipts WHERE resource_id = r.id ORDER BY version DESC LIMIT 1) AS latest_receipt_id
       FROM resources r WHERE r.status = ? ORDER BY r.updated_at DESC LIMIT ?`;
  const rows = status === "all"
    ? await c.env.DB.prepare(sql).bind(limit).all<ResourceRow & { latest_receipt_id: string | null }>()
    : await c.env.DB.prepare(sql).bind(status, limit).all<ResourceRow & { latest_receipt_id: string | null }>();
  return jsonResponse({
    items: rows.results.map((row) => ({
      ...resourcePublic(row),
      latest_receipt_id: row.latest_receipt_id,
    })),
  });
});

app.patch("/api/admin/resources/:id/review", async (c) => {
  const denied = await requireAdmin(c.env, c.req.raw);
  if (denied) return denied;
  const id = Number(c.req.param("id"));
  if (!Number.isInteger(id) || id <= 0) return errorResponse(400, "Invalid resource id.");
  let body: Record<string, unknown>;
  try {
    body = (await c.req.json()) as Record<string, unknown>;
  } catch {
    return errorResponse(400, "Send a JSON review body.");
  }
  try {
    const result = await reviewResource(c.env, id, {
      decision: body.decision as "publish" | "quarantine" | "reject",
      permissionBasis: typeof body.permission_basis === "string" ? body.permission_basis : undefined,
      permissionEvidenceUrl: typeof body.permission_evidence_url === "string" ? body.permission_evidence_url : undefined,
      actor: typeof body.actor === "string" ? body.actor : undefined,
    });
    return jsonResponse({ resource: resourcePublic(result.resource), receipt: serializeReceipt(result.receipt, result.resource) });
  } catch (error) {
    if (error instanceof ReviewError) return errorResponse(400, error.message);
    throw error;
  }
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

app.post("/api/admin/refresh", async (c) => {
  const denied = await requireAdmin(c.env, c.req.raw);
  if (denied) return denied;
  return jsonResponse(await refreshBatch(c.env, 20, new Date()));
});

app.all("/mcp", async (c) => {
  const denied = await requireAdmin(c.env, c.req.raw);
  if (denied) return denied;
  const allowed = await enforceRateLimit(
    c.env.DB,
    `mcp:${clientKey(c.req.raw)}`,
    60,
    60,
    c.env.RATE_LIMIT_ENABLED === "true",
  );
  if (!allowed) return errorResponse(429, "Too many MCP requests. Please slow down and try again shortly.", undefined, 60);
  const handler = createSourceCheckMcpHandler(c.env);
  return handler.fetch(c.req.raw);
});

app.get("/", (c) => {
  return jsonResponse({
    name: "SourceCheck",
    version: c.env.APP_VERSION,
    description: "Deterministic permission and provenance receipts for open-source projects and linked resources.",
    endpoints: [
      "/api/health",
      "/api/policy",
      "/api/checks",
      "/api/lookup",
      "/api/receipts/{id}",
      "/api/verify",
      "/api/queue",
      "/api/resources",
      "/mcp",
    ],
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
