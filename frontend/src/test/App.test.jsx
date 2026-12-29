import React from "react";
import { describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";

import App from "../App.jsx";

function mockFetch(handler) {
  vi.stubGlobal("fetch", vi.fn(async (input, init) => {
    const url = typeof input === "string" ? input : input.url;
    return handler(url, init || {});
  }));
}

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const SAMPLE_CHECK = {
  resource: {
    id: 1,
    kind: "github_repo",
    canonical_key: "github:octocat/hello-world",
    title: "octocat/Hello-World",
    url: "https://github.com/octocat/Hello-World",
    description: "My first repository",
    status: "published",
  },
  receipt: {
    id: "sc_test123",
    version: 1,
    verdict: "verified",
    digest: "a".repeat(64),
    reasons: ["Recognized permissive license (MIT)."],
    obligations: ["Include the copyright and permission notice."],
  },
};

describe("SourceCheck UI", () => {
  it("submits a check and displays the issued receipt", async () => {
    mockFetch((url) => {
      if (url.endsWith("/api/checks")) return jsonResponse(SAMPLE_CHECK, 201);
      return jsonResponse({});
    });
    render(<App />);
    fireEvent.change(screen.getByLabelText("Repository or resource URL"), {
      target: { value: "octocat/Hello-World" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Check permission" }));

    expect(await screen.findByText("Verified permission")).toBeInTheDocument();
    expect(screen.getByText("Recognized permissive license (MIT).")).toBeInTheDocument();
    expect(screen.getByText("a".repeat(64))).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open full receipt/i })).toHaveAttribute(
      "href",
      "/receipt/sc_test123",
    );
  });

  it("shows the public review queue with plain-language reasons", async () => {
    mockFetch((url) => {
      if (url.includes("/api/queue")) {
        return jsonResponse({
          count: 1,
          items: [
            {
              title: "python/cpython",
              url: "https://github.com/python/cpython",
              kind: "github_repo",
              license_spdx: null,
              reasons: ["No machine-readable SPDX license was found."],
              last_checked_at: "2026-12-29T00:00:00.000Z",
            },
          ],
        });
      }
      return jsonResponse({});
    });
    render(<App />);
    await act(async () => {
      fireEvent.click(screen.getByRole("link", { name: "Review queue" }));
    });
    expect(await screen.findByText("python/cpython")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Loading review queue…")).not.toBeInTheDocument());
    expect(screen.getByText("Public review queue")).toBeInTheDocument();
    expect(screen.getByText("No machine-readable SPDX license was found.")).toBeInTheDocument();
    await act(async () => {
      await Promise.resolve();
    });
  });

  it("toggles and persists the light theme", () => {
    render(<App />);
    expect(document.documentElement.dataset.theme).toBe("dark");
    fireEvent.click(screen.getByRole("button", { name: "Switch to light theme" }));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(localStorage.getItem("sourcecheck_theme")).toBe("light");
    fireEvent.click(screen.getByRole("button", { name: "Switch to dark theme" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem("sourcecheck_theme")).toBe("dark");
  });

  it("stores the admin token in sessionStorage only while unlocked", async () => {
    mockFetch((url) => {
      if (url.includes("/api/admin/stats")) return jsonResponse({ resources: { published: 1, quarantine: 2, rejected: 0 }, receipts: 3 });
      if (url.includes("/api/admin/resources")) return jsonResponse({ items: [] });
      if (url.includes("/api/admin/audit-logs")) return jsonResponse({ items: [] });
      return jsonResponse({});
    });
    render(<App />);
    fireEvent.click(screen.getByRole("link", { name: "Admin" }));

    fireEvent.change(screen.getByLabelText("Administrator token"), { target: { value: "secret-token" } });
    fireEvent.click(screen.getByRole("button", { name: /Unlock console/i }));

    expect(await screen.findByText("Review queue")).toBeInTheDocument();
    expect(sessionStorage.getItem("sourcecheck_admin_token")).toBe("secret-token");

    fireEvent.click(screen.getByRole("button", { name: /Lock/i }));
    expect(screen.getByText("Operator access")).toBeInTheDocument();
    expect(sessionStorage.getItem("sourcecheck_admin_token")).toBeNull();
  });
});
