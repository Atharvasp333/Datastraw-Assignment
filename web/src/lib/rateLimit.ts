// A rate limit that works on Vercel. Each request runs in its own short-lived server, so a counter kept in
// memory would be different on every one. The count is kept in the database instead (table rate_limits),
// shared by every server, one row per visitor, route and ten-minute window.
// Plain functions here, tested in tests/rateLimit.test.ts. The route-facing part is in rateLimitRoute.ts.
import { createHash } from "node:crypto";
import type { getSql } from "@/lib/db";

type Sql = ReturnType<typeof getSql>;

export const WINDOW_MS = 10 * 60_000;
/** Requests one visitor may make per window. Generous: a real person starts a few calls and listens to a few previews. */
export const LIMITS = { token: 30, preview: 60 } as const;
export type LimitedRoute = keyof typeof LIMITS;

/**
 * Who is asking. On Vercel, x-real-ip is set by Vercel itself and cannot be forged by the visitor
 * (https://vercel.com/docs/headers/request-headers). Elsewhere the first x-forwarded-for entry is used.
 * With neither (local development) everyone is "unknown", which is fine for one developer.
 */
export function clientIp(headers: Headers): string {
  const real = headers.get("x-real-ip")?.trim();
  if (real) return real.slice(0, 64);
  const forwarded = headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  return forwarded ? forwarded.slice(0, 64) : "unknown";
}

/** The row key: the route and a hash of the address, so the table never holds an IP address. */
export function bucketFor(route: LimitedRoute, ip: string): string {
  return `${route}:${createHash("sha256").update(ip).digest("hex").slice(0, 32)}`;
}

/** The start of the window a moment falls in. */
export const windowStart = (now: number, windowMs: number = WINDOW_MS): Date =>
  new Date(Math.floor(now / windowMs) * windowMs);

export type Verdict = { allowed: boolean; retryAfterSeconds: number };

/** `hits` is the count including this request. Over the limit, the visitor waits for the window to end. */
export function verdict(hits: number, limit: number, now: number, windowMs: number = WINDOW_MS): Verdict {
  const endsAt = windowStart(now, windowMs).getTime() + windowMs;
  return { allowed: hits <= limit, retryAfterSeconds: Math.max(1, Math.ceil((endsAt - now) / 1000)) };
}

/** Count this request and return how many this visitor has made in the current window. */
export async function countHit(sql: Sql, bucket: string, start: Date): Promise<number> {
  const rows = await sql`
    INSERT INTO rate_limits (bucket, window_start, hits)
    VALUES (${bucket}, ${start.toISOString()}::timestamptz, 1)
    ON CONFLICT (bucket, window_start) DO UPDATE SET hits = rate_limits.hits + 1
    RETURNING hits`;
  return Number(rows[0].hits);
}

/** Old windows are of no use. Called now and then, not on every request. */
export async function forgetOldWindows(sql: Sql): Promise<void> {
  await sql`DELETE FROM rate_limits WHERE window_start < now() - interval '1 day'`;
}