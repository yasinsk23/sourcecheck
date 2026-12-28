-- SourceCheck initial schema: resources, deterministic checks, signed receipts, audit log.

CREATE TABLE IF NOT EXISTS resources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL CHECK (kind IN ('github_repo', 'url')),
  canonical_key TEXT NOT NULL UNIQUE,
  url TEXT NOT NULL,
  title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  license_spdx TEXT,
  license_name TEXT,
  license_evidence_url TEXT,
  permission_basis TEXT CHECK (permission_basis IN ('license', 'explicit_permission', 'public_domain', 'unverified')),
  permission_evidence_url TEXT,
  permission_verified_by TEXT,
  permission_verified_at TEXT,
  review_due_at TEXT,
  status TEXT NOT NULL DEFAULT 'quarantine' CHECK (status IN ('published', 'quarantine', 'rejected')),
  reasons_json TEXT NOT NULL DEFAULT '[]',
  obligations_json TEXT NOT NULL DEFAULT '[]',
  stars INTEGER,
  archived INTEGER NOT NULL DEFAULT 0,
  last_checked_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_resources_status ON resources(status, updated_at DESC);

CREATE TABLE IF NOT EXISTS checks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  resource_id INTEGER NOT NULL REFERENCES resources(id) ON DELETE CASCADE,
  check_type TEXT NOT NULL,
  status TEXT NOT NULL,
  reason TEXT NOT NULL,
  evidence_url TEXT,
  checked_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_checks_resource ON checks(resource_id, checked_at DESC);

CREATE TABLE IF NOT EXISTS receipts (
  id TEXT PRIMARY KEY,
  resource_id INTEGER NOT NULL REFERENCES resources(id) ON DELETE CASCADE,
  version INTEGER NOT NULL,
  verdict TEXT NOT NULL CHECK (verdict IN ('verified', 'needs_review', 'restricted', 'stale')),
  reasons_json TEXT NOT NULL DEFAULT '[]',
  obligations_json TEXT NOT NULL DEFAULT '[]',
  evidence_json TEXT NOT NULL DEFAULT '{}',
  digest TEXT NOT NULL,
  issued_at TEXT NOT NULL,
  expires_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_receipts_resource ON receipts(resource_id, version DESC);

CREATE TABLE IF NOT EXISTS audit_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  resource_id INTEGER,
  action TEXT NOT NULL,
  actor TEXT NOT NULL,
  detail_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);

CREATE TABLE IF NOT EXISTS rate_limits (
  key TEXT PRIMARY KEY,
  window_start INTEGER NOT NULL,
  count INTEGER NOT NULL
);
