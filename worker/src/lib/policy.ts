/**
 * Deterministic permission and provenance policy.
 *
 * No model is involved in an approval decision. Every verdict is derived from
 * normalized SPDX evidence, an explicit allowlist, human permission review,
 * and automated freshness checks. Unclear or conditional cases are quarantined
 * with a plain-language reason rather than silently approved.
 */

export type Verdict = "verified" | "needs_review" | "restricted" | "stale";
export type Status = "published" | "quarantine" | "rejected";
export type PermissionBasis = "license" | "explicit_permission" | "public_domain" | "unverified";

export interface LicenseDecision {
  status: Status;
  spdx_id: string | null;
  license_name: string | null;
  osi_approved: boolean;
  reason: string;
  obligations: string[];
}

export interface Evaluation {
  verdict: Verdict;
  status: Status;
  reasons: string[];
  obligations: string[];
}

/** SPDX IDs whose terms permit reuse with attribution and no share-alike requirement. */
export const PERMISSIVE_SPDX: Record<string, [string, string]> = {
  "0BSD": ["BSD Zero Clause License", "Keep the copyright notice if you redistribute the source."],
  "Apache-2.0": [
    "Apache License 2.0",
    "Keep the license and copyright notice, state significant changes, and preserve the NOTICE file if one exists.",
  ],
  "Artistic-2.0": ["Artistic License 2.0", "Keep the license notice and follow its source-modification rules."],
  "BSD-2-Clause": ["BSD 2-Clause \"Simplified\" License", "Keep the copyright notice and license text when redistributing."],
  "BSD-3-Clause": ["BSD 3-Clause \"New\" or \"Revised\" License", "Keep the copyright notice, license text, and do not use contributor names to endorse derived work."],
  "BSL-1.0": ["Boost Software License 1.0", "Keep the copyright and license notice in copies or substantial portions."],
  "CC0-1.0": ["Creative Commons Zero v1.0 Universal", "No attribution is legally required, though crediting the source is good practice."],
  "ISC": ["ISC License", "Keep the copyright notice and permission notice when redistributing."],
  "MIT": ["MIT License", "Include the copyright and permission notice in copies or substantial portions."],
  "PostgreSQL": ["PostgreSQL License", "Keep the copyright and permission notice in copies."],
  "PSF-2.0": ["Python Software Foundation License", "Keep the license notice and note any modifications to licensed files."],
  "Unlicense": ["The Unlicense", "No conditions; the work is dedicated to the public domain."],
  Zlib: ["zlib License", "Do not misrepresent the origin and keep the license notice in source distributions."],
  "MPL-2.0": [
    "Mozilla Public License 2.0",
    "File-level share-alike: modified covered source files must stay under MPL-2.0 and their source must be available.",
  ],
  "EPL-2.0": [
    "Eclipse Public License 2.0",
    "File-level share-alike for modified covered files, plus patent and notice obligations.",
  ],
};

/** Recognized OSI licenses that carry broader share-alike obligations and need review. */
export const CONDITIONAL_SPDX: Record<string, string> = {
  "AGPL-3.0-only": "GNU Affero General Public License v3.0 only",
  "AGPL-3.0-or-later": "GNU Affero General Public License v3.0 or later",
  "GPL-2.0-only": "GNU General Public License v2.0 only",
  "GPL-2.0-or-later": "GNU General Public License v2.0 or later",
  "GPL-3.0-only": "GNU General Public License v3.0 only",
  "GPL-3.0-or-later": "GNU General Public License v3.0 or later",
  "LGPL-2.1-only": "GNU Lesser General Public License v2.1 only",
  "LGPL-2.1-or-later": "GNU Lesser General Public License v2.1 or later",
  "LGPL-3.0-only": "GNU Lesser General Public License v3.0 only",
  "LGPL-3.0-or-later": "GNU Lesser General Public License v3.0 or later",
};

export const LICENSE_ALIASES: Record<string, string> = {
  "GPL-2.0": "GPL-2.0-only",
  "GPL-2.0+": "GPL-2.0-or-later",
  "GPL-3.0": "GPL-3.0-only",
  "GPL-3.0+": "GPL-3.0-or-later",
  "LGPL-2.1": "LGPL-2.1-only",
  "LGPL-2.1+": "LGPL-2.1-or-later",
  "LGPL-3.0": "LGPL-3.0-only",
  "LGPL-3.0+": "LGPL-3.0-or-later",
  "AGPL-3.0": "AGPL-3.0-only",
  "AGPL-3.0+": "AGPL-3.0-or-later",
  "BSD-2-Clause-FreeBSD": "BSD-2-Clause",
  "BSD-3-Clause-Clear": "BSD-3-Clause",
  "apache-2.0": "Apache-2.0",
  mit: "MIT",
};

const PROPRIETARY_MARKERS = [
  "proprietary",
  "commercial",
  "all rights reserved",
  "eula",
  "closed source",
  "no license",
];

const UNKNOWN_MARKERS = ["", "none", "noassertion", "other", "custom", "unknown"];

export function normalizeLicense(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const cleaned = raw.trim();
  if (UNKNOWN_MARKERS.includes(cleaned.toLowerCase())) return null;
  return LICENSE_ALIASES[cleaned] ?? LICENSE_ALIASES[cleaned.toLowerCase()] ?? cleaned;
}

export function evaluateLicense(
  rawSpdxId: string | null | undefined,
  licenseName: string | null = null,
  conflictingEvidence = false,
): LicenseDecision {
  const spdxId = normalizeLicense(rawSpdxId);
  const lowered = (rawSpdxId ?? "").trim().toLowerCase();
  const combined = `${rawSpdxId ?? ""} ${licenseName ?? ""}`.toLowerCase();

  if (conflictingEvidence) {
    return {
      status: "quarantine",
      spdx_id: spdxId,
      license_name: licenseName,
      osi_approved: false,
      reason: "License evidence conflicts between repository metadata and the license text. A reviewer must resolve it.",
      obligations: [],
    };
  }
  if (PROPRIETARY_MARKERS.some((marker) => combined.includes(marker))) {
    return {
      status: "rejected",
      spdx_id: spdxId,
      license_name: licenseName,
      osi_approved: false,
      reason: "The terms are proprietary or restricted. Reuse permission is not granted by an open-source license.",
      obligations: [],
    };
  }
  if (!spdxId || UNKNOWN_MARKERS.includes(lowered)) {
    return {
      status: "quarantine",
      spdx_id: null,
      license_name: licenseName,
      osi_approved: false,
      reason: "No machine-readable SPDX license was found. A reviewer must confirm the terms.",
      obligations: [],
    };
  }
  if (PERMISSIVE_SPDX[spdxId]) {
    const [name, obligation] = PERMISSIVE_SPDX[spdxId];
    return {
      status: "published",
      spdx_id: spdxId,
      license_name: licenseName || name,
      osi_approved: true,
      reason: `Recognized permissive license (${spdxId}) with clear reuse terms.`,
      obligations: [obligation],
    };
  }
  if (CONDITIONAL_SPDX[spdxId]) {
    return {
      status: "quarantine",
      spdx_id: spdxId,
      license_name: licenseName || CONDITIONAL_SPDX[spdxId],
      osi_approved: true,
      reason: `${spdxId} is copyleft and carries share-alike obligations. A human must confirm the intended use before issuing a verified receipt.`,
      obligations: ["Share-alike terms may apply to derivative works or linked software."],
    };
  }
  return {
    status: "quarantine",
    spdx_id: spdxId,
    license_name: licenseName,
    osi_approved: false,
    reason: `"${spdxId}" is not on SourceCheck's reviewed license allowlist. A human must verify the terms.`,
    obligations: [],
  };
}

export interface EvaluateInput {
  kind: "github_repo" | "url";
  license: LicenseDecision;
  permissionBasis: PermissionBasis | null;
  permissionEvidenceUrl: string | null;
  permissionVerifiedAt: string | null;
  reviewDueAt: string | null;
  archived: boolean;
  lastCheckedAt: string | null;
  now: Date;
  freshnessDays: number;
}

/** Combine license, provenance, human review, and freshness into a single verdict. */
export function evaluatePermission(input: EvaluateInput): Evaluation {
  const reasons: string[] = [];
  const obligations: string[] = [...input.license.obligations];
  let verdict: Verdict = "needs_review";
  let status: Status = "quarantine";

  if (input.archived) {
    return {
      verdict: "restricted",
      status: "rejected",
      reasons: ["The upstream project is archived. Permission and maintenance are no longer actively confirmed."],
      obligations: [],
    };
  }
  if (input.license.status === "rejected") {
    return {
      verdict: "restricted",
      status: "rejected",
      reasons: [input.license.reason],
      obligations: [],
    };
  }

  if (input.reviewDueAt && new Date(input.reviewDueAt).getTime() <= input.now.getTime()) {
    reasons.push(`Permission review expired on ${input.reviewDueAt.slice(0, 10)} and must be renewed.`);
    return { verdict: "needs_review", status: "quarantine", reasons, obligations };
  }

  if (input.lastCheckedAt) {
    const ageMs = input.now.getTime() - new Date(input.lastCheckedAt).getTime();
    if (ageMs > input.freshnessDays * 86_400_000) {
      reasons.push(`Source evidence was last checked more than ${input.freshnessDays} days ago and needs a fresh check.`);
      return { verdict: "stale", status: "quarantine", reasons, obligations };
    }
  }

  if (input.kind === "url") {
    const hasReview =
      input.permissionBasis &&
      input.permissionBasis !== "unverified" &&
      input.permissionEvidenceUrl &&
      input.permissionVerifiedAt;
    if (!hasReview) {
      reasons.push("Generic URLs require a reviewer to record a permission basis and an evidence link.");
      return { verdict: "needs_review", status: "quarantine", reasons, obligations };
    }
    if (input.permissionBasis === "public_domain") {
      reasons.push("A reviewer recorded public-domain permission with evidence.");
      return { verdict: "verified", status: "published", reasons, obligations };
    }
    if (input.permissionBasis === "explicit_permission") {
      reasons.push("A reviewer recorded explicit permission from the rights holder with evidence.");
      return { verdict: "verified", status: "published", reasons, obligations };
    }
    // A generic URL with a license basis still needs the license to be clearly identified.
    if (input.license.status === "published") {
      reasons.push(input.license.reason);
      return { verdict: "verified", status: "published", reasons, obligations };
    }
    reasons.push(input.license.reason);
    return { verdict: "needs_review", status: "quarantine", reasons, obligations };
  }

  // GitHub repository path.
  if (input.license.status === "published") {
    reasons.push(input.license.reason);
    reasons.push("Repository is public and not archived.");
    return { verdict: "verified", status: "published", reasons, obligations };
  }
  reasons.push(input.license.reason);
  return { verdict: "needs_review", status: "quarantine", reasons, obligations };
}
