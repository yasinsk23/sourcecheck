import { env, SELF } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

interface RepoFixture {
  spdx_id: string | null;
  name?: string;
  archived?: boolean;
  description?: string;
  stargazers_count?: number;
}

let fixture: RepoFixture | null = null;
const originalFetch = globalThis.fetch;

beforeEach(() => {
  fixture = null;
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    if (url.startsWith("https://api.github.test/repos/")) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            html_url: url.replace("https://api.github.test/repos/", "https://github.com/"),
            description: fixture?.description ?? "A test project",
            archived: fixture?.archived ?? false,
            stargazers_count: fixture?.stargazers_count ?? 100,
            license: fixture
              ? { spdx_id: fixture.spdx_id, name: fixture.name ?? fixture.spdx_id }
              : null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    }
    return originalFetch(input, init);
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

async function post(path: string, body: unknown, token?: string): Promise<Response> {
  return SELF.fetch(`https://example.com${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
  });
}

async function patch(path: string, body: unknown, token?: string): Promise<Response> {
  return SELF.fetch(`https://example.com${path}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
  });
}

describe("SourceCheck API", () => {
  it("exposes health and deterministic policy metadata", async () => {
    const health = await SELF.fetch("https://example.com/api/health");
    expect(health.status).toBe(200);
    const healthBody = (await health.json()) as { status: string; app: string };
    expect(healthBody.status).toBe("ok");
    expect(healthBody.app).toBe("SourceCheck");
    expect(health.headers.get("X-Content-Type-Options")).toBe("nosniff");

    const policy = await SELF.fetch("https://example.com/api/policy");
    const policyBody = (await policy.json()) as { ai_in_approval: boolean; permissive_licenses: unknown[] };
    expect(policyBody.ai_in_approval).toBe(false);
    expect(policyBody.permissive_licenses.length).toBeGreaterThan(5);
  });

  it("issues a verified receipt and badge for a permissive GitHub repository", async () => {
    fixture = { spdx_id: "MIT", name: "MIT License" };
    const response = await post("/api/checks", { input: "octocat/hello-world" });
    expect(response.status).toBe(201);
    const body = (await response.json()) as {
      resource: { status: string; license_spdx: string };
      receipt: { id: string; verdict: string; digest: string; obligations: string[] };
    };
    expect(body.resource.status).toBe("published");
    expect(body.resource.license_spdx).toBe("MIT");
    expect(body.receipt.verdict).toBe("verified");
    expect(body.receipt.digest).toMatch(/^[a-f0-9]{64}$/);
    expect(body.receipt.obligations[0]).toContain("copyright");

    const receipt = await SELF.fetch(`https://example.com/api/receipts/${body.receipt.id}`);
    expect(receipt.status).toBe(200);
    const badge = await SELF.fetch(`https://example.com/api/receipts/${body.receipt.id}/badge`);
    expect(badge.status).toBe(200);
    expect(badge.headers.get("Content-Type")).toContain("image/svg+xml");
    expect(await badge.text()).toContain("verified permission");
  });

  it("quarantines copyleft and rejects archived or proprietary projects", async () => {
    fixture = { spdx_id: "GPL-3.0-only" };
    const gpl = await post("/api/checks", { input: "example/gpl-app" });
    const gplBody = (await gpl.json()) as { receipt: { verdict: string }; resource: { status: string } };
    expect(gplBody.receipt.verdict).toBe("needs_review");
    expect(gplBody.resource.status).toBe("quarantine");

    fixture = { spdx_id: "MIT", archived: true };
    const archived = await post("/api/checks", { input: "example/archived-app" });
    const archivedBody = (await archived.json()) as { receipt: { verdict: string }; resource: { status: string } };
    expect(archivedBody.receipt.verdict).toBe("restricted");
    expect(archivedBody.resource.status).toBe("rejected");

    fixture = { spdx_id: "NOASSERTION", name: "Proprietary" };
    const proprietary = await post("/api/checks", { input: "example/closed-app" });
    const proprietaryBody = (await proprietary.json()) as { receipt: { verdict: string } };
    expect(proprietaryBody.receipt.verdict).toBe("restricted");
  });

  it("quarantines generic URLs until a reviewer records permission evidence", async () => {
    const created = await post("/api/checks", { input: "https://example.org/assets/font.woff2" });
    expect(created.status).toBe(201);
    const first = (await created.json()) as {
      resource: { id: number; status: string };
      receipt: { verdict: string };
    };
    expect(first.receipt.verdict).toBe("needs_review");
    expect(first.resource.status).toBe("quarantine");

    const denied = await patch(
      `/api/admin/resources/${first.resource.id}/review`,
      { decision: "publish" },
      "test-admin-token",
    );
    expect(denied.status).toBe(400);

    const reviewed = await patch(
      `/api/admin/resources/${first.resource.id}/review`,
      {
        decision: "publish",
        permission_basis: "explicit_permission",
        permission_evidence_url: "https://example.org/license/permission",
        actor: "yasinsk",
      },
      "test-admin-token",
    );
    expect(reviewed.status).toBe(200);
    const reviewedBody = (await reviewed.json()) as {
      resource: { status: string; permission_evidence_url: string };
      receipt: { verdict: string; version: number };
    };
    expect(reviewedBody.resource.status).toBe("published");
    expect(reviewedBody.receipt.verdict).toBe("verified");
    expect(reviewedBody.receipt.version).toBe(2);

    // Automated re-checks must not erase human review evidence.
    const recheck = await post("/api/checks", { input: "https://example.org/assets/font.woff2" });
    const recheckBody = (await recheck.json()) as {
      resource: { status: string; permission_evidence_url: string };
      receipt: { verdict: string };
    };
    expect(recheckBody.resource.permission_evidence_url).toBe("https://example.org/license/permission");
    expect(recheckBody.receipt.verdict).toBe("verified");

    const listed = await SELF.fetch("https://example.com/api/resources");
    const listedBody = (await listed.json()) as { items: { canonical_key: string }[] };
    expect(listedBody.items.some((item) => item.canonical_key === "url:example.org/assets/font.woff2")).toBe(true);
  });

  it("protects admin endpoints and exposes review history", async () => {
    const unauthenticated = await SELF.fetch("https://example.com/api/admin/stats");
    expect(unauthenticated.status).toBe(401);
    const wrongToken = await SELF.fetch("https://example.com/api/admin/stats", {
      headers: { Authorization: "Bearer wrong" },
    });
    expect(wrongToken.status).toBe(401);
    const stats = await SELF.fetch("https://example.com/api/admin/stats", {
      headers: { Authorization: "Bearer test-admin-token" },
    });
    expect(stats.status).toBe(200);
    const logs = await SELF.fetch("https://example.com/api/admin/audit-logs", {
      headers: { Authorization: "Bearer test-admin-token" },
    });
    expect(logs.status).toBe(200);
    const logsBody = (await logs.json()) as { items: unknown[] };
    expect(logsBody.items.length).toBeGreaterThan(0);
  });

  it("rejects unsafe or invalid submissions", async () => {
    const privateUrl = await post("/api/checks", { input: "http://127.0.0.1/secret" });
    expect(privateUrl.status).toBe(400);
    const badInput = await post("/api/checks", { input: "not a url" });
    expect(badInput.status).toBe(400);
    const lookup = await SELF.fetch("https://example.com/api/lookup?input=unknown/project");
    expect(lookup.status).toBe(404);
  });
});
