import assert from "node:assert/strict";
import { test } from "node:test";
import { LIMITS, WINDOW_MS, bucketFor, clientIp, countHit, verdict, windowStart } from "../src/lib/rateLimit.ts";
import { providerNotice, NOTICES } from "../src/lib/notices.ts";

test("the visitor is told apart by the address Vercel sets, which the visitor cannot forge", () => {
  assert.equal(clientIp(new Headers({ "x-real-ip": "203.0.113.7", "x-forwarded-for": "1.1.1.1, 2.2.2.2" })), "203.0.113.7");
  assert.equal(clientIp(new Headers({ "x-forwarded-for": "198.51.100.4, 10.0.0.1" })), "198.51.100.4");
  assert.equal(clientIp(new Headers()), "unknown");
  assert.equal(clientIp(new Headers({ "x-real-ip": "  " })), "unknown");
  assert.ok(clientIp(new Headers({ "x-real-ip": "x".repeat(500) })).length <= 64);
});

test("the stored key is a hash, never the address, and differs by route and by visitor", () => {
  const a = bucketFor("token", "203.0.113.7");
  assert.ok(a.startsWith("token:"));
  assert.ok(!a.includes("203.0.113.7"));
  assert.equal(a, bucketFor("token", "203.0.113.7"));
  assert.notEqual(a, bucketFor("preview", "203.0.113.7"));
  assert.notEqual(a, bucketFor("token", "203.0.113.8"));
  assert.match(a, /^token:[0-9a-f]{32}$/);
});

test("windows are ten minutes long and aligned to the clock", () => {
  assert.equal(WINDOW_MS, 600_000);
  const at = Date.parse("2026-01-15T12:07:30.000Z");
  assert.equal(windowStart(at).toISOString(), "2026-01-15T12:00:00.000Z");
  assert.equal(windowStart(Date.parse("2026-01-15T12:10:00.000Z")).toISOString(), "2026-01-15T12:10:00.000Z");
});

test("a request is allowed up to the limit and refused after it, with the wait until the window ends", () => {
  const at = Date.parse("2026-01-15T12:07:30.000Z"); // 2.5 minutes before the window ends
  assert.deepEqual(verdict(1, 30, at), { allowed: true, retryAfterSeconds: 150 });
  assert.equal(verdict(30, 30, at).allowed, true);
  assert.deepEqual(verdict(31, 30, at), { allowed: false, retryAfterSeconds: 150 });
  assert.equal(verdict(1, 30, Date.parse("2026-01-15T12:09:59.999Z")).retryAfterSeconds, 1); // never 0
});

test("the limits are generous: a visitor can start many calls and play many previews", () => {
  assert.ok(LIMITS.token >= 20 && LIMITS.preview >= 40);
});

test("counting a request sends one atomic upsert with the bucket and the window", async () => {
  const seen: { text: string; values: unknown[] }[] = [];
  const sql = ((strings: TemplateStringsArray, ...values: unknown[]) => {
    seen.push({ text: strings.join("?"), values });
    return Promise.resolve([{ hits: "7" }]);
  }) as never;
  const start = new Date("2026-01-15T12:00:00.000Z");
  assert.equal(await countHit(sql, "token:abc", start), 7);
  assert.equal(seen.length, 1);
  assert.match(seen[0].text, /INSERT INTO rate_limits/);
  assert.match(seen[0].text, /ON CONFLICT \(bucket, window_start\) DO UPDATE SET hits = rate_limits\.hits \+ 1/);
  assert.deepEqual(seen[0].values, ["token:abc", "2026-01-15T12:00:00.000Z"]);
});

test("when every service has failed, the screen says so, and says a backup was tried", () => {
  assert.match(providerNotice("llm").detail, /language model service and its backup/);
  assert.match(providerNotice("tts").detail, /voice service and its backup/);
  assert.doesNotMatch(providerNotice("stt").detail, /backup/);
  assert.equal(providerNotice("llm").kind, "error");
  assert.equal(providerNotice(null).title, "Aria had a problem");
  assert.equal(NOTICES.rateLimited.kind, "error");
});
