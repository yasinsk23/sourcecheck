import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, Lock, RefreshCw, ShieldCheck, Unlock } from "lucide-react";
import { api, getAdminToken, setAdminToken } from "../api.js";

const DECISIONS = [
  { value: "publish", label: "Publish (verified)" },
  { value: "quarantine", label: "Quarantine (needs review)" },
  { value: "reject", label: "Reject (restricted)" },
];

const BASES = [
  { value: "license", label: "License" },
  { value: "explicit_permission", label: "Explicit permission" },
  { value: "public_domain", label: "Public domain" },
];

function AdminDashboard({ onLock }) {
  const [stats, setStats] = useState(null);
  const [resources, setResources] = useState([]);
  const [logs, setLogs] = useState([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [selected, setSelected] = useState(null);
  const [decision, setDecision] = useState("publish");
  const [basis, setBasis] = useState("explicit_permission");
  const [evidenceUrl, setEvidenceUrl] = useState("");
  const [actor, setActor] = useState("admin");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const [s, r, l] = await Promise.all([
        api("/api/admin/stats", { admin: true }),
        api(`/api/admin/resources?status=${encodeURIComponent(statusFilter)}&limit=100`, { admin: true }),
        api("/api/admin/audit-logs?limit=30", { admin: true }),
      ]);
      setStats(s);
      setResources(r.items || []);
      setLogs(l.items || []);
    } catch (err) {
      if (err.status === 401) {
        onLock();
        return;
      }
      setError(err.message);
    }
  }, [statusFilter, onLock]);

  useEffect(() => {
    load();
  }, [load]);

  function choose(resource) {
    setSelected(resource);
    setDecision(resource.status === "published" ? "quarantine" : "publish");
    setBasis(resource.permission_basis || "explicit_permission");
    setEvidenceUrl(resource.permission_evidence_url || "");
    setMessage("");
    setError("");
  }

  async function submitReview(event) {
    event.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api(`/api/admin/resources/${selected.id}/review`, {
        method: "PATCH",
        admin: true,
        body: {
          decision,
          permission_basis: basis,
          permission_evidence_url: evidenceUrl,
          actor,
        },
      });
      setMessage(`Receipt ${result.receipt.id} issued (${result.receipt.verdict}).`);
      setSelected(null);
      setEvidenceUrl("");
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function refreshDue() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api("/api/admin/refresh", { method: "POST", admin: true });
      setMessage(`Re-checked ${result.checked} repositories; ${result.changed} changed verdict.`);
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="admin-page">
      <div className="page-head admin-head">
        <div>
          <p className="eyebrow">Operator console</p>
          <h1>Review queue</h1>
          <p className="lede">Human evidence gate for quarantined resources and scheduled freshness refreshes.</p>
        </div>
        <div className="admin-actions">
          <button className="ghost-btn" type="button" onClick={refreshDue} disabled={busy}>
            <RefreshCw size={15} /> Refresh due
          </button>
          <button
            className="ghost-btn"
            type="button"
            onClick={() => {
              setAdminToken("");
              onLock();
            }}
          >
            <Lock size={15} /> Lock
          </button>
        </div>
      </div>

      {stats && (
        <div className="stat-grid">
          <div className="stat-card">
            <span>Published</span>
            <strong>{stats.resources.published}</strong>
          </div>
          <div className="stat-card">
            <span>Needs review</span>
            <strong>{stats.resources.quarantine}</strong>
          </div>
          <div className="stat-card">
            <span>Restricted</span>
            <strong>{stats.resources.rejected}</strong>
          </div>
          <div className="stat-card">
            <span>Receipts issued</span>
            <strong>{stats.receipts}</strong>
          </div>
        </div>
      )}

      {message && <p className="success-banner" role="status">{message}</p>}
      {error && <p className="error-banner" role="alert">{error}</p>}

      <section className="info-card">
        <div className="digest-head">
          <h2>Resources</h2>
          <div className="filter-tabs" role="group" aria-label="Filter by status">
            {["all", "quarantine", "published", "rejected"].map((status) => (
              <button
                key={status}
                type="button"
                className={statusFilter === status ? "filter-tab active" : "filter-tab"}
                onClick={() => setStatusFilter(status)}
              >
                {status}
              </button>
            ))}
          </div>
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Resource</th>
                <th>License</th>
                <th>Status</th>
                <th>Reasons</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {resources.map((item) => (
                <tr key={item.id}>
                  <td>
                    <strong>{item.title}</strong>
                    <div className="cell-sub mono">{item.canonical_key}</div>
                  </td>
                  <td className="mono">{item.license_spdx || "—"}</td>
                  <td>
                    <span className={`status-pill status-${item.status}`}>{item.status}</span>
                  </td>
                  <td className="cell-reasons">{(item.reasons || []).join(" ")}</td>
                  <td className="cell-actions">
                    <button className="ghost-btn small" type="button" onClick={() => choose(item)}>
                      Review
                    </button>
                    {item.latest_receipt_id && (
                      <Link className="ghost-btn small" to={`/receipt/${item.latest_receipt_id}`}>
                        Receipt
                      </Link>
                    )}
                    <a className="ghost-btn small" href={item.url} target="_blank" rel="noreferrer">
                      <ExternalLink size={13} />
                    </a>
                  </td>
                </tr>
              ))}
              {resources.length === 0 && (
                <tr>
                  <td colSpan={5} className="muted empty-cell">
                    No resources in this view yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {selected && (
        <section className="info-card review-panel">
          <div className="digest-head">
            <h2>Review: {selected.title}</h2>
            <button className="ghost-btn small" type="button" onClick={() => setSelected(null)}>
              Cancel
            </button>
          </div>
          <p className="muted">Current reasons: {(selected.reasons || []).join(" ")}</p>
          <form className="review-form" onSubmit={submitReview}>
            <label>
              Decision
              <select value={decision} onChange={(event) => setDecision(event.target.value)}>
                {DECISIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Permission basis
              <select value={basis} onChange={(event) => setBasis(event.target.value)}>
                {BASES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="span-2">
              HTTPS evidence URL (required to publish)
              <input
                type="url"
                value={evidenceUrl}
                onChange={(event) => setEvidenceUrl(event.target.value)}
                placeholder="https://example.org/license/permission"
              />
            </label>
            <label>
              Reviewer name
              <input
                type="text"
                value={actor}
                onChange={(event) => setActor(event.target.value)}
                maxLength={80}
              />
            </label>
            <div className="form-submit">
              <button className="primary-btn" type="submit" disabled={busy}>
                {busy ? "Saving…" : "Save review & issue receipt"}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="info-card">
        <h2>Recent audit events</h2>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Action</th>
                <th>Actor</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {logs.slice(0, 20).map((log) => (
                <tr key={log.id}>
                  <td className="mono">{String(log.created_at || "").replace("T", " ").slice(0, 19)}</td>
                  <td className="mono">{log.action}</td>
                  <td>{log.actor}</td>
                  <td className="cell-reasons mono">{log.detail_json}</td>
                </tr>
              ))}
              {logs.length === 0 && (
                <tr>
                  <td colSpan={4} className="muted empty-cell">
                    No audit events yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export default function AdminPage() {
  const [token, setToken] = useState(() => getAdminToken());
  const [input, setInput] = useState("");
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);

  async function unlock(event) {
    event.preventDefault();
    if (!input.trim()) return;
    setChecking(true);
    setError("");
    setAdminToken(input.trim());
    try {
      await api("/api/admin/stats", { admin: true });
      setToken(input.trim());
      setInput("");
    } catch (err) {
      setAdminToken("");
      setError(err.status === 401 ? "That administrator token was rejected." : err.message);
    } finally {
      setChecking(false);
    }
  }

  if (!token) {
    return (
      <div className="admin-login glass-window">
        <span className="brand-mark large">
          <ShieldCheck size={28} strokeWidth={1.8} />
        </span>
        <h1>Operator access</h1>
        <p className="muted">
          Enter the <code>ADMIN_API_TOKEN</code> configured as a Worker secret. It is kept in sessionStorage,
          cleared when you lock the console, and never bundled into the site.
        </p>
        <form onSubmit={unlock} className="login-form">
          <label className="sr-only" htmlFor="admin-token">
            Administrator token
          </label>
          <input
            id="admin-token"
            type="password"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Administrator bearer token"
            autoComplete="off"
          />
          <button className="primary-btn" type="submit" disabled={checking || !input.trim()}>
            <Unlock size={16} /> {checking ? "Verifying…" : "Unlock console"}
          </button>
        </form>
        {error && <p className="error-banner" role="alert">{error}</p>}
      </div>
    );
  }

  return <AdminDashboard onLock={() => setToken("")} />;
}
