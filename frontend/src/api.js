export const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");
const TOKEN_KEY = "sourcecheck_admin_token";

export function getAdminToken() {
  try {
    return sessionStorage.getItem(TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

export function setAdminToken(token) {
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    // Storage can be disabled in private browsing; admin simply stays locked.
  }
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export async function api(path, { method = "GET", body, admin = false } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = getAdminToken();
  if (admin && token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Could not reach the SourceCheck API. Please try again shortly.", 0);
  }
  const text = await response.text();
  let data;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    throw new ApiError(`Unexpected response (${response.status}).`, response.status);
  }
  if (!response.ok) {
    throw new ApiError(data.detail || `Request failed (${response.status}).`, response.status);
  }
  return data;
}

export function badgeUrl(receiptId, digest) {
  const base = `${API_BASE}/api/receipts/${encodeURIComponent(receiptId)}/badge`;
  return digest ? `${base}?digest=${encodeURIComponent(digest)}` : base;
}

export function receiptApiUrl(receiptId) {
  return `${API_BASE}/api/receipts/${encodeURIComponent(receiptId)}`;
}
