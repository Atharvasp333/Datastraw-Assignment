import { NotConfigured, getSql } from "@/lib/db";
import { LIMITS, type LimitedRoute, bucketFor, clientIp, countHit, forgetOldWindows, verdict, windowStart } from "@/lib/rateLimit";

const CLEANUP_CHANCE = 0.02;

/**
 * Count this request against the visitor's limit for the route. Returns a 429 response if they are over it,
 * or null to carry on. If the database cannot be asked (not configured, down, table missing) it carries on:
 * a limiter problem must never stop a customer from calling.
 */
export async function limitRequest(route: LimitedRoute, request: Request): Promise<Response | null> {
  try {
    const sql = getSql();
    const now = Date.now();
    const hits = await countHit(sql, bucketFor(route, clientIp(request.headers)), windowStart(now));
    if (Math.random() < CLEANUP_CHANCE) void forgetOldWindows(sql).catch(() => {});
    const result = verdict(hits, LIMITS[route], now);
    if (result.allowed) return null;
    return Response.json(
      { error: "rate_limited", retry_after_s: result.retryAfterSeconds },
      { status: 429, headers: { "Retry-After": String(result.retryAfterSeconds), "Cache-Control": "no-store" } },
    );
  } catch (error) {
    if (!(error instanceof NotConfigured)) {
      console.error("rate limiter skipped:", (error as { code?: string } | null)?.code ?? (error as Error)?.name);
    }
    return null;
  }
}