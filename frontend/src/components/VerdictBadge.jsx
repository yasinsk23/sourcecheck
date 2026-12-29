import React from "react";

const META = {
  verified: { label: "Verified permission", tone: "verified" },
  needs_review: { label: "Needs review", tone: "review" },
  restricted: { label: "Restricted", tone: "restricted" },
  stale: { label: "Evidence stale", tone: "stale" },
};

export default function VerdictBadge({ verdict }) {
  const meta = META[verdict] || META.needs_review;
  return <span className={`verdict-badge tone-${meta.tone}`}>{meta.label}</span>;
}
