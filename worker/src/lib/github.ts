import type { Env } from "../env";

export class SubmissionError extends Error {}

export interface ParsedSubmission {
  kind: "github_repo" | "url";
  canonicalKey: string;
  url: string;
  title: string;
  owner?: string;
  repo?: string;
}

const REPO_NAME = "[A-Za-z0-9_.-]+";
const GITHUB_URL = new RegExp(
  `^https?:\\/\\/(?:www\\.)?github\\.com\\/(${REPO_NAME})\\/(${REPO_NAME})(?:\\.git)?\\/?$`,
  "i",
);
const SHORTHAND = new RegExp(`^(${REPO_NAME})\\/(${REPO_NAME})(?:\\.git)?$`);

function normalizeRepoName(name: string): string {
  return name.replace(/\.git$/i, "");
}

/** Accept owner/repo, a github.com URL, or a public HTTPS/HTTP resource URL. */
export function parseSubmission(rawInput: string): ParsedSubmission {
  const raw = rawInput.trim();
  if (!raw || raw.length > 2000) {
    throw new SubmissionError("Enter a GitHub owner/repo or a public http(s) URL (up to 2000 characters).");
  }

  const githubMatch = raw.match(GITHUB_URL);
  if (githubMatch) {
    const owner = githubMatch[1];
    const repo = normalizeRepoName(githubMatch[2]);
    const canonicalKey = `github:${owner.toLowerCase()}/${repo.toLowerCase()}`;
    return {
      kind: "github_repo",
      canonicalKey,
      url: `https://github.com/${owner}/${repo}`,
      title: `${owner}/${repo}`,
      owner,
      repo,
    };
  }

  const shorthandMatch = raw.match(SHORTHAND);
  if (shorthandMatch) {
    const owner = shorthandMatch[1];
    const repo = normalizeRepoName(shorthandMatch[2]);
    const canonicalKey = `github:${owner.toLowerCase()}/${repo.toLowerCase()}`;
    return {
      kind: "github_repo",
      canonicalKey,
      url: `https://github.com/${owner}/${repo}`,
      title: `${owner}/${repo}`,
      owner,
      repo,
    };
  }

  let parsed: URL;
  try {
    parsed = new URL(raw);
  } catch {
    throw new SubmissionError("That does not look like a GitHub repository or a valid URL.");
  }
  if (parsed.protocol !== "https:" && parsed.protocol !== "http:") {
    throw new SubmissionError("Only http and https URLs can be checked.");
  }
  if (parsed.username || parsed.password) {
    throw new SubmissionError("URLs with embedded credentials are not accepted.");
  }
  const host = parsed.hostname.toLowerCase();
  if (
    host === "localhost" ||
    host === "127.0.0.1" ||
    host === "::1" ||
    host.startsWith("10.") ||
    host.startsWith("192.168.") ||
    /^172\.(1[6-9]|2\d|3[01])\./.test(host)
  ) {
    throw new SubmissionError("Private or local addresses cannot be checked.");
  }
  const path = parsed.pathname.replace(/\/+$/, "") || "/";
  const cleanUrl = `${parsed.protocol}//${parsed.host}${path}`;
  return {
    kind: "url",
    canonicalKey: `url:${host}${path.toLowerCase()}`,
    url: cleanUrl,
    title: `${host}${path === "/" ? "" : path}`,
  };
}

export interface GithubMetadata {
  spdxId: string | null;
  licenseName: string | null;
  licenseEvidenceUrl: string | null;
  description: string;
  stars: number | null;
  archived: boolean;
  htmlUrl: string;
}

interface GithubApiResponse {
  full_name?: string;
  html_url?: string;
  description?: string | null;
  archived?: boolean;
  stargazers_count?: number;
  license?: {
    spdx_id?: string | null;
    name?: string | null;
    path?: string | null;
    url?: string | null;
    html_url?: string | null;
  } | null;
  message?: string;
}

export async function fetchGithubMetadata(
  env: Env,
  owner: string,
  repo: string,
): Promise<GithubMetadata> {
  const base = (env.GITHUB_API_URL || "https://api.github.com").replace(/\/+$/, "");
  const headers: Record<string, string> = {
    "User-Agent": "SourceCheck",
    Accept: "application/vnd.github+json",
  };
  if (env.GITHUB_TOKEN) headers.Authorization = `Bearer ${env.GITHUB_TOKEN}`;

  let response: Response;
  try {
    response = await fetch(`${base}/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}`, {
      headers,
      signal: AbortSignal.timeout(8000),
    });
  } catch {
    throw new SubmissionError("GitHub could not be reached right now. Try again shortly.");
  }
  if (response.status === 404) {
    throw new SubmissionError("That GitHub repository was not found or is private.");
  }
  if (response.status === 403 || response.status === 429) {
    throw new SubmissionError("GitHub's API rate limit was reached. Try again later.");
  }
  if (!response.ok) {
    throw new SubmissionError(`GitHub returned status ${response.status}.`);
  }
  const data = (await response.json()) as GithubApiResponse;
  const spdx = data.license?.spdx_id;
  const licenseSpdx = spdx && spdx !== "NOASSERTION" ? spdx : null;
  const licensePath = data.license?.path;
  const htmlUrl = data.html_url || `https://github.com/${owner}/${repo}`;
  // GitHub's REST license object exposes a canonical license definition URL;
  // fall back to the repo's LICENSE file path when present.
  const licenseEvidenceUrl =
    data.license?.html_url ||
    data.license?.url ||
    (licensePath ? `${htmlUrl}/blob/HEAD/${licensePath}` : null);

  return {
    spdxId: licenseSpdx,
    licenseName: data.license?.name ?? null,
    licenseEvidenceUrl,
    description: data.description ?? "",
    stars: typeof data.stargazers_count === "number" ? data.stargazers_count : null,
    archived: Boolean(data.archived),
    htmlUrl,
  };
}
