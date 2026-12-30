import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, Copy, ExternalLink, FileText, Search, ShieldAlert } from "lucide-react";
import { api, badgeUrl, receiptApiUrl } from "../api.js";
import VerdictBadge from "../components/VerdictBadge.jsx";

const EXAMPLES = ["octocat/Hello-World", "https://example.org/assets/font.woff2"];

function ReceiptSummary({ result }) {
  const { resource, receipt } = result;
  const [copied, setCopied] = useState(false);
  const embed = `<img src="${badgeUrl(receipt.id)}" alt="SourceCheck: ${receipt.verdict.replace("_", " ")}" />`;

  async function copyEmbed() {
    try {
      await navigator.clipboard.writeText(embed);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <section className="receipt-summary glass-window" aria-live="polite">
      <div className="summary-head">
        <div>
          <p className="eyebrow">Receipt issued · v{receipt.version}</p>
          <h2>{resource.title}</h2>
          <a className="resource-url" href={resource.url} target="_blank" rel="noreferrer">
            {resource.url} <ExternalLink size={14} />
          </a>
        </div>
        <VerdictBadge verdict={receipt.verdict} />
      </div>

      <img className="badge-preview" src={badgeUrl(receipt.id)} alt={`SourceCheck badge: ${receipt.verdict}`} />

      <div className="summary-grid">
        <div className="summary-block">
          <h3>Why this verdict</h3>
          <ul className="reason-list">
            {receipt.reasons.map((reason, index) => (
              <li key={index}>{reason}</li>
            ))}
          </ul>
        </div>
        <div className="summary-block">
          <h3>What you must do</h3>
          {receipt.obligations.length > 0 ? (
            <ul className="reason-list">
              {receipt.obligations.map((obligation, index) => (
                <li key={index}>{obligation}</li>
              ))}
            </ul>
          ) : (
            <p className="muted">No reuse obligations were recorded for this verdict.</p>
          )}
        </div>
      </div>

      <div className="digest-row">
        <span className="mono-label">SHA-256 digest</span>
        <code>{receipt.digest}</code>
      </div>

      <div className="summary-actions">
        <Link className="primary-btn" to={`/receipt/${receipt.id}`}>
          Open full receipt <ArrowRight size={16} />
        </Link>
        <button className="ghost-btn" type="button" onClick={copyEmbed}>
          {copied ? <CheckCircle2 size={16} /> : <Copy size={16} />}
          {copied ? "Copied embed" : "Copy badge embed"}
        </button>
        <a className="ghost-btn" href={receiptApiUrl(receipt.id)} target="_blank" rel="noreferrer">
          <FileText size={16} /> JSON
        </a>
      </div>
    </section>
  );
}

export default function HomePage() {
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  async function submit(value) {
    const trimmed = value.trim();
    if (!trimmed) return;
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const data = await api("/api/checks", { method: "POST", body: { input: trimmed } });
      setResult(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="home-page">
      <section className="hero glass-window">
        <div className="hero-copy">
          <p className="eyebrow">Open-source permissions, explained</p>
          <h1>
            Permission receipts <span>you can verify.</span>
          </h1>
          <p className="lede">
            Paste a GitHub repository or any public URL. SourceCheck checks the license, provenance, and evidence
            freshness with deterministic code — never a model — and issues a hashed receipt you can embed anywhere.
          </p>

          <form
            className="check-form"
            onSubmit={(event) => {
              event.preventDefault();
              submit(input);
            }}
          >
            <div className="check-field">
              <Search size={19} aria-hidden="true" />
              <input
                type="text"
                value={input}
                onChange={(event) => setInput(event.target.value)}
                placeholder="owner/repo or https://example.org/resource"
                aria-label="Repository or resource URL"
                autoComplete="off"
                spellCheck="false"
              />
              <button className="primary-btn" type="submit" disabled={loading || !input.trim()}>
                {loading ? "Checking…" : "Check permission"}
              </button>
            </div>
            <div className="example-row">
              <span>Try:</span>
              {EXAMPLES.map((example) => (
                <button
                  key={example}
                  type="button"
                  className="example-chip"
                  onClick={() => {
                    setInput(example);
                    submit(example);
                  }}
                >
                  {example}
                </button>
              ))}
            </div>
          </form>

          {error && (
            <p className="error-banner" role="alert">
              <ShieldAlert size={16} /> {error}
            </p>
          )}
        </div>

        <aside className="hero-specimen" aria-label="Specimen receipt">
          <div className="specimen-head">
            <span className="specimen-label">Specimen receipt</span>
            <span className="specimen-dot" aria-hidden="true" />
          </div>
          <div className="specimen-verdict">
            <CheckCircle2 size={18} aria-hidden="true" /> Verified permission
          </div>
          <dl className="specimen-rows">
            <div>
              <dt>Resource</dt>
              <dd>owner/repository</dd>
            </div>
            <div>
              <dt>License</dt>
              <dd>MIT</dd>
            </div>
            <div>
              <dt>Digest</dt>
              <dd>sha256:••••••••</dd>
            </div>
          </dl>
          <p className="specimen-note">
            Illustrative only. Live receipts carry the actual resource, verdict, evidence, and SHA-256 digest.
          </p>
        </aside>
      </section>

      {result && <ReceiptSummary result={result} />}

      <section className="how-grid" aria-label="How SourceCheck works">
        <article className="info-card how-card how-lead">
          <span className="step-num">01</span>
          <h2>Deterministic policy</h2>
          <p>
            Permissive SPDX licenses earn a verified receipt. Copyleft, custom, or unclear terms are quarantined
            with a plain-English explanation instead of a guess.
          </p>
        </article>
        <article className="info-card how-card">
          <span className="step-num">02</span>
          <h2>Human evidence gate</h2>
          <p>
            Generic URLs never self-approve. A reviewer records a permission basis, an HTTPS evidence link, and a
            review expiry date before a verified receipt is issued.
          </p>
        </article>
        <article className="info-card how-card">
          <span className="step-num">03</span>
          <h2>Freshness &amp; digest</h2>
          <p>
            Scheduled checks catch license changes, archived projects, and stale evidence. Every receipt is hashed
            so anyone can verify what was asserted.
          </p>
        </article>
      </section>
    </div>
  );
}
