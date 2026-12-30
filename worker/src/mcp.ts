/** Stateless Streamable HTTP MCP server for SourceCheck operators.
 *
 * Authenticated with the same ADMIN_API_TOKEN bearer token as /api/admin/*.
 * Every approval decision remains deterministic; MCP tools only supply evidence,
 * run checks, and advance batches.
 */

import { McpServer } from "@modelcontextprotocol/server";
import { createMcpHandler } from "agents/mcp/server";
import { z } from "zod";

import type { Env } from "./env";
import { freshnessDays } from "./env";
import { SubmissionError, parseSubmission } from "./lib/github";
import { serializeReceipt, type ReceiptRow, type ResourceRow } from "./lib/receipts";
import { refreshBatch, resourcePublic, reviewResource, ReviewError, runCheck } from "./lib/service";

function jsonResult(data: unknown) {
  return { content: [{ type: "text" as const, text: JSON.stringify(data, null, 2) }] };
}

function errorResult(message: string) {
  return { isError: true, content: [{ type: "text" as const, text: message }] };
}

function parseJsonObject(value: unknown): unknown {
  if (typeof value !== "string") return null;
  try {
    return JSON.parse(value);
  } catch {
    return null;
  }
}

function createSourceCheckMcpServer(env: Env): McpServer {
  const server = new McpServer({
    name: "sourcecheck-admin",
    version: env.APP_VERSION || "0.1.0",
  });

  server.registerTool(
    "get_status",
    {
      description:
        "Return resource counts by status, total receipts, stale evidence count, and expired permission review count.",
    },
    async () => {
      const rows = await env.DB.prepare(
        "SELECT status, COUNT(*) AS count FROM resources GROUP BY status",
      ).all<{ status: string; count: number }>();
      const counts: Record<string, number> = { published: 0, quarantine: 0, rejected: 0 };
      for (const row of rows.results) counts[row.status] = Number(row.count);
      const [receipts, stale, expired] = await Promise.all([
        env.DB.prepare("SELECT COUNT(*) AS count FROM receipts").first<{ count: number }>(),
        env.DB.prepare(
          "SELECT COUNT(*) AS count FROM resources WHERE last_checked_at < ?",
        ).bind(new Date(Date.now() - freshnessDays(env) * 86_400_000).toISOString()).first<{ count: number }>(),
        env.DB.prepare(
          "SELECT COUNT(*) AS count FROM resources WHERE review_due_at IS NOT NULL AND review_due_at <= ?",
        ).bind(new Date().toISOString()).first<{ count: number }>(),
      ]);
      return jsonResult({
        resources: counts,
        receipts: Number(receipts?.count ?? 0),
        stale_evidence: Number(stale?.count ?? 0),
        expired_reviews: Number(expired?.count ?? 0),
        freshness_days: freshnessDays(env),
      });
    },
  );

  server.registerTool(
    "get_receipt",
    {
      description: "Inspect a receipt by its sc_ id, including evidence, digest, obligations, and check history.",
      inputSchema: z.object({ receipt_id: z.string().min(1).max(80) }),
    },
    async ({ receipt_id }) => {
      const receipt = await env.DB
        .prepare("SELECT * FROM receipts WHERE id = ?")
        .bind(receipt_id)
        .first<ReceiptRow>();
      if (!receipt) return errorResult(`Receipt '${receipt_id}' was not found.`);
      const resource = await env.DB
        .prepare("SELECT * FROM resources WHERE id = ?")
        .bind(receipt.resource_id)
        .first<ResourceRow>();
      if (!resource) return errorResult("Resource for this receipt was not found.");
      const checks = await env.DB
        .prepare("SELECT * FROM checks WHERE resource_id = ? ORDER BY checked_at DESC LIMIT 20")
        .bind(resource.id)
        .all();
      return jsonResult({
        receipt: serializeReceipt(receipt, resource),
        checks: checks.results,
      });
    },
  );

  server.registerTool(
    "get_resource",
    {
      description: "Look up a resource by numeric id or by submission input (owner/repo or URL), with its latest receipt.",
      inputSchema: z.object({
        id: z.number().int().positive().optional(),
        input: z.string().min(1).max(2000).optional(),
      }),
    },
    async ({ id, input }) => {
      let resource: ResourceRow | null = null;
      if (id) {
        resource = await env.DB.prepare("SELECT * FROM resources WHERE id = ?").bind(id).first<ResourceRow>();
      } else if (input) {
        try {
          const parsed = parseSubmission(input);
          resource = await env.DB
            .prepare("SELECT * FROM resources WHERE canonical_key = ?")
            .bind(parsed.canonicalKey)
            .first<ResourceRow>();
        } catch (error) {
          return errorResult(error instanceof SubmissionError ? error.message : "Invalid input.");
        }
      } else {
        return errorResult("Provide either 'id' or 'input'.");
      }
      if (!resource) return errorResult("Resource not found.");
      const receipt = await env.DB
        .prepare("SELECT * FROM receipts WHERE resource_id = ? ORDER BY version DESC LIMIT 1")
        .bind(resource.id)
        .first<ReceiptRow>();
      return jsonResult({
        resource: resourcePublic(resource),
        latest_receipt: receipt ? serializeReceipt(receipt, resource) : null,
      });
    },
  );

  server.registerTool(
    "list_review_queue",
    {
      description: "List quarantined and/or rejected resources awaiting human permission review, with plain-language reasons.",
      inputSchema: z.object({
        status: z.enum(["quarantine", "rejected", "all"]).optional(),
        limit: z.number().int().min(1).max(100).optional(),
      }),
    },
    async ({ status = "quarantine", limit = 50 }) => {
      const rows = status === "all"
        ? await env.DB
            .prepare(
              "SELECT * FROM resources WHERE status IN ('quarantine', 'rejected') ORDER BY updated_at DESC LIMIT ?",
            )
            .bind(limit)
            .all<ResourceRow>()
        : await env.DB
            .prepare("SELECT * FROM resources WHERE status = ? ORDER BY updated_at DESC LIMIT ?")
            .bind(status, limit)
            .all<ResourceRow>();
      return jsonResult({
        status,
        count: rows.results.length,
        items: rows.results.map(resourcePublic),
      });
    },
  );

  server.registerTool(
    "check_submission",
    {
      description: "Run the deterministic permission and provenance policy on a GitHub owner/repo or public URL and issue a receipt.",
      inputSchema: z.object({ input: z.string().min(1).max(2000) }),
    },
    async ({ input }) => {
      try {
        const parsed = parseSubmission(input);
        const result = await runCheck(env, parsed, new Date());
        return jsonResult({
          resource: resourcePublic(result.resource),
          receipt: serializeReceipt(result.receipt, result.resource),
        });
      } catch (error) {
        return errorResult(error instanceof SubmissionError ? error.message : "Check failed.");
      }
    },
  );

  server.registerTool(
    "review_resource",
    {
      description:
        "Record a human permission decision. Publishing requires a verified permission basis and an HTTPS evidence URL; proprietary or archived resources cannot be approved.",
      inputSchema: z.object({
        id: z.number().int().positive(),
        decision: z.enum(["publish", "quarantine", "reject"]),
        permission_basis: z.enum(["license", "explicit_permission", "public_domain"]).optional(),
        permission_evidence_url: z.string().url().optional(),
        actor: z.string().min(1).max(80).optional(),
      }),
    },
    async ({ id, decision, permission_basis, permission_evidence_url, actor }) => {
      try {
        const result = await reviewResource(env, id, {
          decision,
          permissionBasis: permission_basis,
          permissionEvidenceUrl: permission_evidence_url,
          actor,
        });
        return jsonResult({
          resource: resourcePublic(result.resource),
          receipt: serializeReceipt(result.receipt, result.resource),
        });
      } catch (error) {
        return errorResult(error instanceof ReviewError ? error.message : "Review failed.");
      }
    },
  );

  server.registerTool(
    "get_license_changes",
    {
      description:
        "Return recent license or archive-state changes detected by automated re-checks, with the old and new values.",
      inputSchema: z.object({ limit: z.number().int().min(1).max(100).optional() }),
    },
    async ({ limit = 50 }) => {
      const rows = await env.DB
        .prepare(
          "SELECT * FROM audit_logs WHERE action IN ('license.changed', 'archived.changed') ORDER BY created_at DESC LIMIT ?",
        )
        .bind(limit)
        .all();
      return jsonResult({
        count: rows.results.length,
        items: rows.results.map((row) => ({
          ...row,
          detail: parseJsonObject((row as { detail_json?: unknown }).detail_json),
        })),
      });
    },
  );

  server.registerTool(
    "refresh_due",
    {
      description: "Re-check up to 20 due GitHub repositories against upstream license and archive state.",
      inputSchema: z.object({ limit: z.number().int().min(1).max(20).optional() }),
    },
    async ({ limit = 20 }) => jsonResult(await refreshBatch(env, limit, new Date())),
  );

  server.registerTool(
    "get_audit_logs",
    {
      description: "Return the most recent audit events across submissions, reviews, and refreshes.",
      inputSchema: z.object({ limit: z.number().int().min(1).max(100).optional() }),
    },
    async ({ limit = 50 }) => {
      const rows = await env.DB
        .prepare("SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT ?")
        .bind(limit)
        .all();
      return jsonResult({
        items: rows.results.map((row) => ({
          ...row,
          detail: parseJsonObject((row as { detail_json?: unknown }).detail_json),
        })),
      });
    },
  );

  return server;
}

export function createSourceCheckMcpHandler(env: Env) {
  return createMcpHandler(() => createSourceCheckMcpServer(env), {
    route: "/mcp",
    responseMode: "json",
    corsOptions: false,
    allowedHostnames: [
      "sourcecheck-api.yasinshaiksk23.workers.dev",
      "localhost",
      "127.0.0.1",
    ],
    allowedOriginHostnames: ["sourcecheck-76c.pages.dev", "localhost", "127.0.0.1"],
  });
}
