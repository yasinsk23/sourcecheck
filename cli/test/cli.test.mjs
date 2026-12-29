import assert from "node:assert/strict";
import { createServer } from "node:http";
import { after, before, describe, it } from "node:test";
import { computeDigest, run } from "../src/index.mjs";

let server;
let baseUrl;
let calls = [];
let receipt;

before(async () => {
  receipt = {
    id: "sc_cli_test",
    version: 1,
    verdict: "verified",
    reasons: ["Recognized permissive license (MIT)."],
    obligations: ["Include the copyright and permission notice."],
    evidence: { license_spdx: "MIT", permission_basis: null },
    digest: "",
    issued_at: "2026-12-29T00:00:00.000Z",
    resource: {
      canonical_key: "github:example/project",
      title: "example/project",
      url: "https://github.com/example/project",
      license_spdx: "MIT",
      status: "published",
    },
  };
  receipt.digest = computeDigest(receipt);

  server = createServer(async (req, res) => {
    calls.push(`${req.method} ${req.url}`);
    let body = "";
    for await (const chunk of req) body += chunk;
    res.setHeader("Content-Type", "application/json");
    if (req.url?.startsWith("/api/lookup") || req.url === "/api/checks") {
      res.end(JSON.stringify({ receipt, resource: receipt.resource }));
    } else if (req.url === "/api/verify") {
      res.end(
        JSON.stringify({
          valid: true,
          digest_matches: true,
          is_latest: true,
          current_verdict: "verified",
        }),
      );
    } else {
      res.statusCode = 404;
      res.end(JSON.stringify({ detail: "Not found" }));
    }
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  baseUrl = `http://127.0.0.1:${server.address().port}`;
});

after(async () => {
  await new Promise((resolve) => server.close(resolve));
});

describe("sourcecheck CLI", () => {
  it("verifies a receipt digest locally and prints a plain-English summary", async () => {
    calls = [];
    const result = await run(["example/project", "--api", baseUrl]);
    assert.equal(result.exitCode, 0);
    assert.match(result.output, /example\/project \[verified\]/);
    assert.match(result.output, /OK \(local SHA-256 match\)/);
    assert.match(result.output, /Latest:\s+yes/);
    assert.ok(calls.includes("GET /api/lookup?input=example%2Fproject"));
    assert.ok(calls.includes("POST /api/verify"));
  });

  it("detects a tampered receipt payload", async () => {
    const tampered = { ...receipt, verdict: "restricted", reasons: ["Injected"] };
    assert.notEqual(computeDigest(tampered), receipt.digest);
    const originalFetch = globalThis.fetch;
    globalThis.fetch = async () => new Response(JSON.stringify({ receipt: tampered, resource: receipt.resource }));
    try {
      const result = await run(["example/project", "--json", "--api", baseUrl]);
      const parsed = JSON.parse(result.output);
      assert.equal(parsed.local_digest_valid, false);
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  it("supports --check, --json, --help, and --version", async () => {
    calls = [];
    const checked = await run(["example/project", "--check", "--json", "--api", baseUrl]);
    assert.equal(checked.exitCode, 0);
    assert.ok(calls.includes("POST /api/checks"));
    assert.equal(JSON.parse(checked.output).local_digest_valid, true);
    assert.match((await run(["--help"])).output, /Usage:/);
    assert.equal((await run(["--version"])).output, "0.1.0");
    assert.equal((await run([])).exitCode, 1);
  });
});
