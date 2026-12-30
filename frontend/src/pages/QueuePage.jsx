import React, { useEffect, useState } from "react";
import { ExternalLink, ShieldAlert } from "lucide-react";
import { api } from "../api.js";

export default function QueuePage() {
  const [state, setState] = useState({ items: [], loading: true, error: "" });

  useEffect(() => {
    let active = true;
    api("/api/queue?limit=50")
      .then((data) => {
        if (active) setState({ items: data.items || [], loading: false, error: "" });
      })
      .catch((err) => {
        if (active) setState({ items: [], loading: false, error: err.message });
      });
    return () => {
      active = false;
    };
  }, []);

  const { items, loading, error } = state;

  return (
    <div className="queue-page">
      <div className="page-head">
        <p className="eyebrow">Transparency log</p>
        <h1>Public review queue</h1>
        <p className="lede">
          Resources that did not meet the deterministic permission policy and are waiting for human review. Nothing
          here is published as a verified receipt, and private reviewer evidence is never shown.
        </p>
      </div>

      {loading && (
        <div className="queue-list" aria-busy="true">
          <p className="sr-only">Loading review queue…</p>
          {Array.from({ length: 3 }).map((_, index) => (
            <div key={index} className="info-card skeleton-card" aria-hidden="true">
              <div className="skeleton-line w-30" />
              <div className="skeleton-line w-60" />
              <div className="skeleton-line w-100" />
              <div className="skeleton-line w-80" />
            </div>
          ))}
        </div>
      )}
      {error && <p className="error-banner" role="alert">{error}</p>}
      {!loading && !error && items.length === 0 && (
        <div className="state-card">
          <h2>Queue is clear</h2>
          <p className="muted">No resources are currently awaiting review.</p>
        </div>
      )}

      <div className="queue-list">
        {items.map((item, index) => (
          <article key={`${item.url}-${index}`} className="info-card queue-card">
            <div className="card-top">
              <span className="status-pill status-quarantine">needs review</span>
              {item.license_spdx && <span className="license-chip">{item.license_spdx}</span>}
              <span className="kind-chip">{item.kind === "github_repo" ? "GitHub" : "URL"}</span>
            </div>
            <h3>{item.title}</h3>
            <a className="resource-url" href={item.url} target="_blank" rel="noreferrer">
              {item.url} <ExternalLink size={14} />
            </a>
            <p className="queue-reason">
              <ShieldAlert size={16} aria-hidden="true" />
              <span>{(item.reasons || []).join(" ")}</span>
            </p>
            {item.last_checked_at && (
              <p className="muted mono">Last checked {item.last_checked_at.slice(0, 10)}</p>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
