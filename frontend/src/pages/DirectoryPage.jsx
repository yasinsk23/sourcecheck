import React, { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, Search } from "lucide-react";
import { api } from "../api.js";

export default function DirectoryPage() {
  const [items, setItems] = useState([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api(`/api/resources?page=${page}&page_size=24`)
      .then((data) => {
        if (active) {
          setItems(data.items || []);
          setTotal(Number(data.total || 0));
        }
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [page]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter((item) =>
      [item.title, item.url, item.license_spdx, item.description].some((field) =>
        String(field || "").toLowerCase().includes(q),
      ),
    );
  }, [items, query]);

  return (
    <div className="directory-page">
      <div className="page-head">
        <p className="eyebrow">Public ledger</p>
        <h1>Verified receipts</h1>
        <p className="lede">
          Resources that passed deterministic license, provenance, and freshness checks, or received a documented
          human permission review.
        </p>
      </div>

      <div className="directory-toolbar">
        <div className="check-field compact">
          <Search size={18} aria-hidden="true" />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Filter by name, URL, or license"
            aria-label="Filter receipts"
          />
        </div>
        <span className="count-label">{total} published</span>
      </div>

      {loading && (
        <div className="directory-grid" aria-busy="true">
          <p className="sr-only">Loading directory…</p>
          {Array.from({ length: 6 }).map((_, index) => (
            <div key={index} className="info-card skeleton-card" aria-hidden="true">
              <div className="skeleton-line w-30" />
              <div className="skeleton-line w-70" />
              <div className="skeleton-line w-100" />
              <div className="skeleton-line w-50" />
            </div>
          ))}
        </div>
      )}
      {error && <p className="error-banner" role="alert">{error}</p>}
      {!loading && !error && filtered.length === 0 && (
        <div className="state-card">
          <h2>No receipts yet</h2>
          <p className="muted">Run your first check from the home page to populate the directory.</p>
          <Link className="primary-btn" to="/">Check a resource</Link>
        </div>
      )}

      <div className="directory-grid">
        {filtered.map((item) => (
          <article key={item.id} className="info-card resource-card">
            <div className="card-top">
              <span className="kind-chip">{item.kind === "github_repo" ? "GitHub" : "URL"}</span>
              {item.license_spdx && <span className="license-chip">{item.license_spdx}</span>}
            </div>
            <h3>{item.title}</h3>
            {item.description && <p className="muted clamp">{item.description}</p>}
            <div className="card-meta">
              {item.stars !== null && <span>★ {item.stars}</span>}
              <span>Checked {item.last_checked_at ? item.last_checked_at.slice(0, 10) : "—"}</span>
            </div>
            <div className="card-actions">
              {item.latest_receipt_id && (
                <Link className="primary-btn small" to={`/receipt/${item.latest_receipt_id}`}>
                  View receipt
                </Link>
              )}
              <a className="ghost-btn small" href={item.url} target="_blank" rel="noreferrer">
                Source <ExternalLink size={14} />
              </a>
            </div>
          </article>
        ))}
      </div>

      {total > 24 && (
        <div className="pagination">
          <button className="ghost-btn" type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
            Previous
          </button>
          <span>Page {page}</span>
          <button
            className="ghost-btn"
            type="button"
            disabled={page * 24 >= total}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
