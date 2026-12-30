import { SELF } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderBadge, sha256Hex } from "../src/lib/receipts";

const originalFetch = globalThis.fetch;
let fixtureSpdx = "MIT";

beforeEach(() => {
  fixtureSpdx = "MIT";
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    if (url.startsWith("https://api.github.test/repos/")) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            html_url: url.replace("https://api.github.test/repos/", "https://github.com/"),
            description: "Badge test project",
            archived: false,
            stargazers_count: 10,
            license: { spdx_id: fixtureSpdx, name: fixtureSpdx === "NOASSERTION" ? "Other" : fixtureSpdx },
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

async function post(path: string, body: unknown) {
  return SELF.fetch(`https://example.com${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

describe("Badges and receipt verification", () => {
  it("renders distinct accessible SVG badges for every verdict", async () => {
    const cases: [string, string, string][] = [
      ["verified", "verified permission", "#15803d"],
      ["needs_review", "needs review", "#b45309"],
      ["restricted", "restricted", "#b91c1c"],
      ["stale", "evidence stale", "#475569"],
    ];
    for (const [verdict, label, color] of cases) {
      const svg = renderBadge(verdict, "0123456789abcdef");
      expect(svg).toContain(`aria-label="SourceCheck: ${label}"`);
      expect(svg).toContain(color);
      expect(svg).toContain("01234567");
    }
    // Untrusted verdict strings are XML-escaped.
    expect(renderBadge('<script>"', "abcdef1234567890")).not.toContain("<script>");
  });

  it("verifies a digest and detects tampered payloads", async () => {
    const created = await post("/api/checks", { input: "octocat/badge-repo" });
    const first = (await created.json()) as {
      resource: { id: number };
      receipt: Record<string, unknown> & { id: string; digest: string };
    };

    const ok = await post("/api/verify", { id: first.receipt.id, digest: first.receipt.digest });
    expect(ok.status).toBe(200);
    const okBody = (await ok.json()) as { valid: boolean; digest_matches: boolean; is_latest: boolean };
    expect(okBody.valid).toBe(true);
    expect(okBody.digest_matches).toBe(true);
    expect(okBody.is_latest).toBe(true);

    const wrong = await post("/api/verify", { id: first.receipt.id, digest: "f".repeat(64) });
    const wrongBody = (await wrong.json()) as { valid: boolean };
    expect(wrongBody.valid).toBe(false);

    const fullValid = await post("/api/verify", first.receipt);
    expect(((await fullValid.json()) as { payload_untampered: boolean }).payload_untampered).toBe(true);

    const tampered = { ...first.receipt, verdict: "verified", reasons: ["Injected reason"] };
    const fullInvalid = await post("/api/verify", tampered);
    const invalidBody = (await fullInvalid.json()) as {
      valid: boolean;
      payload_untampered: boolean;
      recomputed_digest: string;
    };
    expect(invalidBody.payload_untampered).toBe(false);
    expect(invalidBody.valid).toBe(false);
    expect(invalidBody.recomputed_digest).not.toBe(first.receipt.digest);
  });

  it("flags pinned badge mismatches and records license changes", async () => {
    fixtureSpdx = "MIT";
    const first = await post("/api/checks", { input: "octocat/license-watch" });
    const firstBody = (await first.json()) as {
      resource: { id: number };
      receipt: { id: string; digest: string; verdict: string };
    };
    expect(firstBody.receipt.verdict).toBe("verified");

    fixtureSpdx = "GPL-3.0-only";
    const second = await post("/api/checks", { input: "octocat/license-watch" });
    const secondBody = (await second.json()) as {
      receipt: { id: string; digest: string; verdict: string; version: number };
    };
    expect(secondBody.receipt.version).toBe(2);
    expect(secondBody.receipt.verdict).toBe("needs_review");

    const audit = await SELF.fetch("https://example.com/api/admin/audit-logs", {
      headers: { Authorization: "Bearer test-admin-token" },
    });
    const auditBody = (await audit.json()) as { items: { action: string; detail_json: string }[] };
    const change = auditBody.items.find((item) => item.action === "license.changed");
    expect(change).toBeDefined();
    expect(change?.detail_json).toContain("MIT");
    expect(change?.detail_json).toContain("GPL-3.0-only");

    const pinnedOld = await SELF.fetch(
      `https://example.com/api/receipts/${secondBody.receipt.id}/badge?digest=${firstBody.receipt.digest}`,
    );
    expect(await pinnedOld.text()).toContain("pinned digest outdated");

    const pinnedCurrent = await SELF.fetch(
      `https://example.com/api/receipts/${secondBody.receipt.id}/badge?digest=${secondBody.receipt.digest}`,
    );
    expect(await pinnedCurrent.text()).toContain("needs review");
  });

  it("publishes quarantined items on the trust queue without private evidence", async () => {
    const created = await post("/api/checks", { input: "https://example.org/public/statement" });
    const createdBody = (await created.json()) as { resource: { id: number } };
    await SELF.fetch(`https://example.com/api/admin/resources/${createdBody.resource.id}/review`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer test-admin-token",
      },
      body: JSON.stringify({
        decision: "publish",
        permission_basis: "explicit_permission",
        permission_evidence_url: "https://example.org/private/evidence",
        actor: "secret-reviewer",
      }),
    });
    const response = await SELF.fetch("https://example.com/api/queue");
    expect(response.status).toBe(200);
    const data = (await response.json()) as { items: Record<string, unknown>[] };
    expect(data.items.some((item) => item.url === "https://example.org/public/statement")).toBe(false);
    const baseline = data.items.length;

    await post("/api/checks", { input: "https://example.org/unclear/license" });
    const queue = await SELF.fetch("https://example.com/api/queue");
    const queued = (await queue.json()) as { count: number; items: Record<string, unknown>[] };
    expect(queued.count).toBe(baseline + 1);
    const target = queued.items.find((item) => item.url === "https://example.org/unclear/license");
    expect(target).toBeDefined();
    expect(target?.reasons).toBeDefined();
    expect(JSON.stringify(target)).not.toContain("private/evidence");
    expect(JSON.stringify(target)).not.toContain("secret-reviewer");
  });

  it("issues a new version when human review changes the verdict", async () => {
    const created = await post("/api/checks", { input: "https://example.org/assets/palette.ico" });
    const first = (await created.json()) as {
      resource: { id: number };
      receipt: { id: string; digest: string; verdict: string };
    };
    expect(first.receipt.verdict).toBe("needs_review");

    const reviewed = await SELF.fetch(
      `https://example.com/api/admin/resources/${first.resource.id}/review`,
      {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer test-admin-token",
        },
        body: JSON.stringify({
          decision: "publish",
          permission_basis: "explicit_permission",
          permission_evidence_url: "https://example.org/license/palette",
          actor: "reviewer",
        }),
      },
    );
    expect(reviewed.status).toBe(200);
    const second = (await reviewed.json()) as {
      receipt: { id: string; digest: string; verdict: string; version: number };
    };
    expect(second.receipt.verdict).toBe("verified");
    expect(second.receipt.version).toBe(2);
    expect(second.receipt.digest).not.toBe(first.receipt.digest);

    const oldCheck = await post("/api/verify", { id: first.receipt.id, digest: first.receipt.digest });
    const oldBody = (await oldCheck.json()) as {
      valid: boolean;
      is_latest: boolean;
      current_verdict: string;
      current_digest: string;
    };
    expect(oldBody.valid).toBe(true);
    expect(oldBody.is_latest).toBe(false);
    expect(oldBody.current_verdict).toBe("verified");
    expect(oldBody.current_digest).toBe(second.receipt.digest);

    expect(await sha256Hex("abc")).toMatch(/^[a-f0-9]{64}$/);
  });
});
