import type { Env } from "../env";
import { allowedOrigins } from "../env";

export const SECURITY_HEADERS: Record<string, string> = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
  "Cross-Origin-Opener-Policy": "same-origin",
};

export function withSecurityHeaders(
  response: Response,
  env: Env,
  request: Request,
  requestId: string,
): Response {
  const headers = new Headers(response.headers);
  for (const [key, value] of Object.entries(SECURITY_HEADERS)) {
    headers.set(key, value);
  }
  headers.set("X-Request-ID", requestId);

  const origin = request.headers.get("Origin");
  if (origin && (allowedOrigins(env).has(origin) || origin === env.FRONTEND_ORIGIN)) {
    headers.set("Access-Control-Allow-Origin", origin);
    headers.set("Vary", "Origin");
    headers.set("Access-Control-Expose-Headers", "X-Request-ID");
  }
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

export function jsonResponse(
  data: unknown,
  status = 200,
  cacheControl?: string,
): Response {
  const headers: Record<string, string> = {
    "Content-Type": "application/json; charset=utf-8",
  };
  if (cacheControl) headers["Cache-Control"] = cacheControl;
  return new Response(JSON.stringify(data, null, 2), { status, headers });
}

export function errorResponse(
  status: number,
  detail: string,
  errors?: unknown[],
  retryAfterSeconds?: number,
): Response {
  const response = jsonResponse(errors ? { detail, errors } : { detail }, status);
  if (retryAfterSeconds) response.headers.set("Retry-After", String(retryAfterSeconds));
  return response;
}
