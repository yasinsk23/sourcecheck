import { SELF } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const originalFetch = globalThis.fetch;

beforeEach(() => {
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    if (url.startsWith("https://api.github.test/repos/")) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            html_url: url.replace("https://api.github.test/repos/", "https://github.com/"),
            description: "MCP test project",
            archived: false,
            stargazers_count: 42,
            license: { spdx_id: "MIT", name: "MIT License" },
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

async function rpc(method: string, params: Record<string, unknown> = {}, token = "test-admin-token") {
  return SELF.fetch("http://localhost/mcp", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json, text/event-stream",
      "MCP-Protocol-Version": "2025-06-18",
      Host: "localhost",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
  });
}

async function mcpJson<T>(response: Response): Promise<T> {
  const text = await response.text();
  if (text.trim().startsWith("{")) return JSON.parse(text) as T;
  const dataLine = text.split(/\r?\n/).filter((line) => line.startsWith("data:")).pop();
  if (!dataLine) throw new Error(`MCP response did not contain JSON data: ${text.slice(0, 200)}`);
  return JSON.parse(dataLine.slice(5).trim()) as T;
}

async function callTool(name: string, args: Record<string, unknown> = {}) {
  const response = await rpc("tools/call", { name, arguments: args });
  expect(response.status).toBe(200);
  const data = await mcpJson<{
    result?: { content?: { text?: string }[]; isError?: boolean };
  }>(response);
  return {
    isError: Boolean(data.result?.isError),
    text: data.result?.content?.[0]?.text ?? "",
  };
}

describe("SourceCheck MCP server", () => {
  it("requires the admin bearer token", async () => {
    const response = await rpc("initialize", {}, "wrong-token");
    expect(response.status).toBe(401);
  });

  it("initializes and lists operator tools", async () => {
    const init = await rpc("initialize", {
      protocolVersion: "2025-06-18",
      capabilities: {},
      clientInfo: { name: "test", version: "1" },
    });
    expect(init.status).toBe(200);
    const initBody = await mcpJson<{ result: { serverInfo: { name: string } } }>(init);
    expect(initBody.result.serverInfo.name).toBe("sourcecheck-admin");

    const list = await rpc("tools/list");
    const listBody = await mcpJson<{ result: { tools: { name: string }[] } }>(list);
    const names = listBody.result.tools.map((tool) => tool.name);
    expect(names).toEqual(
      expect.arrayContaining([
        "get_status",
        "get_receipt",
        "get_resource",
        "list_review_queue",
        "check_submission",
        "review_resource",
        "refresh_due",
        "get_audit_logs",
        "get_license_changes",
      ]),
    );
  });

  it("exposes recent license changes through get_license_changes", async () => {
    const changes = await callTool("get_license_changes", { limit: 5 });
    expect(changes.isError).toBe(false);
    const body = JSON.parse(changes.text) as { count: number; items: unknown[] };
    expect(Array.isArray(body.items)).toBe(true);
    expect(body.count).toBe(body.items.length);
  });

  it("checks a submission and reviews a quarantined URL through tools", async () => {
    const checked = await callTool("check_submission", { input: "octocat/mcp-repo" });
    expect(checked.isError).toBe(false);
    const checkedBody = JSON.parse(checked.text) as {
      receipt: { verdict: string; id: string };
    };
    expect(checkedBody.receipt.verdict).toBe("verified");

    const receipt = await callTool("get_receipt", { receipt_id: checkedBody.receipt.id });
    expect(receipt.isError).toBe(false);
    expect(JSON.parse(receipt.text).receipt.digest).toMatch(/^[a-f0-9]{64}$/);

    const urlCheck = await callTool("check_submission", { input: "https://example.net/doc/license" });
    const urlBody = JSON.parse(urlCheck.text) as { resource: { id: number }; receipt: { verdict: string } };
    expect(urlBody.receipt.verdict).toBe("needs_review");

    const queue = await callTool("list_review_queue", { status: "quarantine" });
    expect(JSON.parse(queue.text).count).toBeGreaterThanOrEqual(1);

    const reviewed = await callTool("review_resource", {
      id: urlBody.resource.id,
      decision: "publish",
      permission_basis: "explicit_permission",
      permission_evidence_url: "https://example.net/permission",
      actor: "mcp-operator",
    });
    expect(reviewed.isError).toBe(false);
    expect(JSON.parse(reviewed.text).receipt.verdict).toBe("verified");

    const status = await callTool("get_status");
    expect(JSON.parse(status.text).resources.published).toBeGreaterThanOrEqual(2);
  });
});
