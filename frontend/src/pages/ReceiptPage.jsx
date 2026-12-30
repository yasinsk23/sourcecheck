import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, CheckCircle2, Copy, ExternalLink, FileJson } from "lucide-react";
import { api, badgeUrl, receiptApiUrl } from "../api.js";
import VerdictBadge from "../components/VerdictBadge.jsx";

export default function ReceiptPage() {
  const { id } = useParams();
  const [receipt, setReceipt] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");
  const [verification, setVerification] = useState(null);
  const [verifying, setVerifying] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api(`/api/receipts/${encodeURIComponent(id)}`)
      .then((data) => {
        if (active) setReceipt(data);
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
  }, [id]);

  async function verifyDigest() {
    setVerifying(true);
    try {
      const result = await api("/api/verify", { method: "POST", body: receipt });
      setVerification(result);
    } finally {
      setVerifying(false);
    }
  }

  async function copy(key, text) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(key);
      setTimeout(() => setCopied(""), 1800);
    } catch {
      setCopied("");
    }
  }

  if (loading) {
    return (
      <div className="receipt-page" aria-busy="true">
        <div className="info-card skeleton-card" aria-hidden="true">
          <p className="sr-only">Loading receipt…</p>
          <div className="skeleton-line w-30" />
          <div className="skeleton-line w-60 skeleton-title" />
          <div className="skeleton-line w-80" />
          <div className="skeleton-line w-100" />
          <div className="skeleton-line w-40" />
        </div>
      </div>
    );
  }
  if (error || !receipt) {
    return (
      <div className="state-card">
        <h2>Receipt unavailable</h2>
        <p className="muted">{error || "This receipt does not exist."}</p>
        <Link className="primary-btn" to="/">
          <ArrowLeft size={16} /> Run a check
        </Link>
      </div>
    );
  }

  const { resource, evidence } = receipt;
  const embed = `<img src="${badgeUrl(receipt.id)}" alt="SourceCheck: ${receipt.verdict.replace("_", " ")}" />`;
  const pinnedEmbed = `<img src="${badgeUrl(receipt.id, receipt.digest)}" alt="SourceCheck: pinned receipt ${receipt.digest.slice(0, 8)}" />`;
  const evidenceItems = [
    ["License SPDX", evidence.license_spdx],
    ["License name", evidence.license_name],
    ["License evidence", evidence.license_evidence_url],
    ["Permission basis", evidence.permission_basis],
    ["Permission evidence", evidence.permission_evidence_url],
    ["Permission verified", evidence.permission_verified_at],
    ["Review due", evidence.review_due_at],
    ["Last checked", evidence.last_checked_at],
  ];

  return (
    <div className="receipt-page">
      <Link className="back-link" to="/">
        <ArrowLeft size={16} /> New check
      </Link>

      <section className="receipt-hero glass-window">
        <div className="summary-head">
          <div>
            <p className="eyebrow">
              {receipt.id} · version {receipt.version} · issued {receipt.issued_at.slice(0, 10)}
            </p>
            <h1>{resource.title}</h1>
            <a className="resource-url" href={resource.url} target="_blank" rel="noreferrer">
              {resource.url} <ExternalLink size={14} />
            </a>
          </div>
          <VerdictBadge verdict={receipt.verdict} />
        </div>
        {resource.description && <p className="muted resource-description">{resource.description}</p>}
        <img className="badge-preview" src={badgeUrl(receipt.id)} alt={`SourceCheck badge: ${receipt.verdict}`} />
      </section>

      <div className="receipt-columns">
        <section className="info-card">
          <h2>Decision &amp; obligations</h2>
          <h3>Reasons</h3>
          <ul className="reason-list">
            {receipt.reasons.map((reason, index) => (
              <li key={index}>{reason}</li>
            ))}
          </ul>
          <h3>Obligations</h3>
          {receipt.obligations.length > 0 ? (
            <ul className="reason-list">
              {receipt.obligations.map((obligation, index) => (
                <li key={index}>{obligation}</li>
              ))}
            </ul>
          ) : (
            <p className="muted">No specific obligations recorded.</p>
          )}
        </section>

        <section className="info-card">
          <h2>Evidence record</h2>
          <dl className="evidence-list">
            {evidenceItems.map(([label, value]) => (
              <div key={label} className="evidence-row">
                <dt>{label}</dt>
                <dd>
                  {value ? (
                    /^https?:\/\//.test(value) ? (
                      <a href={value} target="_blank" rel="noreferrer">
                        {value} <ExternalLink size={12} />
                      </a>
                    ) : (
                      <span>{value}</span>
                    )
                  ) : (
                    <span className="muted">—</span>
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      </div>

      <section className="info-card digest-card">
        <div className="digest-head">
          <h2>Receipt integrity</h2>
          <button className="ghost-btn" type="button" onClick={() => copy("digest", receipt.digest)}>
            {copied === "digest" ? <CheckCircle2 size={15} /> : <Copy size={15} />}
            {copied === "digest" ? "Copied" : "Copy digest"}
          </button>
        </div>
        <code className="digest-code">{receipt.digest}</code>
        <p className="muted">
          SHA-256 over the canonical receipt payload (resource, verdict, reasons, obligations, evidence, version,
          and issue time).
        </p>
        <div className="summary-actions">
          <button className="ghost-btn" type="button" onClick={verifyDigest} disabled={verifying}>
            {verifying ? "Verifying…" : "Verify this receipt"}
          </button>
        </div>
        {verification && (
          <p className={verification.valid ? "success-banner" : "error-banner"} role="status">
            {verification.valid
              ? verification.is_latest
                ? "Digest verified and this is the latest receipt."
                : `Digest verified; a newer receipt (${verification.current_verdict}) exists.`
              : "Digest did not match the stored receipt."}
          </p>
        )}
      </section>

      <section className="info-card">
        <div className="digest-head">
          <h2>Embed this badge</h2>
          <button className="ghost-btn" type="button" onClick={() => copy("embed", embed)}>
            {copied === "embed" ? <CheckCircle2 size={15} /> : <Copy size={15} />}
            {copied === "embed" ? "Copied" : "Copy HTML"}
          </button>
        </div>
        <code className="digest-code">{embed}</code>
        <div className="digest-head">
          <h3>Pin this receipt digest</h3>
          <button className="ghost-btn" type="button" onClick={() => copy("pinned", pinnedEmbed)}>
            {copied === "pinned" ? <CheckCircle2 size={15} /> : <Copy size={15} />}
            {copied === "pinned" ? "Copied" : "Copy pinned HTML"}
          </button>
        </div>
        <code className="digest-code">{pinnedEmbed}</code>
        <p className="muted">
          A pinned badge shows <strong>pinned digest outdated</strong> if the resource later gets a different receipt.
        </p>
        <div className="summary-actions">
          <a className="ghost-btn" href={receiptApiUrl(receipt.id)} target="_blank" rel="noreferrer">
            <FileJson size={15} /> Receipt JSON
          </a>
        </div>
      </section>
    </div>
  );
}
