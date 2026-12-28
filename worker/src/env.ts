export interface Env {
  DB: D1Database;
  ENVIRONMENT: string;
  APP_VERSION: string;
  FRONTEND_ORIGIN: string;
  ALLOWED_ORIGINS: string;
  GITHUB_API_URL: string;
  GITHUB_TOKEN?: string;
  ADMIN_API_TOKEN?: string;
  RATE_LIMIT_ENABLED: string;
  SCHEDULER_ENABLED: string;
  FRESHNESS_DAYS: string;
  REVIEW_VALID_DAYS: string;
  TEST_MIGRATIONS?: unknown;
}

export const LOCAL_ADMIN_TOKEN = "sourcecheck-local-admin";

export function allowedOrigins(env: Env): Set<string> {
  return new Set(
    (env.ALLOWED_ORIGINS ?? "")
      .split(",")
      .map((value) => value.trim())
      .filter(Boolean),
  );
}

/**
 * Production requires a real administrator secret. Never fall back to the
 * documented local token outside local/test environments.
 */
export function validateAdminToken(env: Env, supplied: string | null): boolean {
  const expected = env.ADMIN_API_TOKEN;
  if (!supplied || !expected) return false;
  if (env.ENVIRONMENT === "production" && expected === LOCAL_ADMIN_TOKEN) return false;
  return supplied === expected;
}

export function freshnessDays(env: Env): number {
  const value = Number(env.FRESHNESS_DAYS ?? 7);
  return Number.isFinite(value) && value > 0 ? value : 7;
}

export function reviewValidDays(env: Env): number {
  const value = Number(env.REVIEW_VALID_DAYS ?? 365);
  return Number.isFinite(value) && value > 0 ? value : 365;
}
