import assert from "node:assert/strict";
import { test } from "node:test";
import {
  callSeconds,
  callsPerDay,
  countBy,
  dayKey,
  followUpReasons,
  followUps,
  mean,
  median,
  parseRange,
  parseReason,
  parseSince,
  rangeStart,
  share,
  summarize,
  toDashboardRow,
  type DashboardRow,
} from "../src/lib/dashboard.ts";
import { formatDuration, formatPercent } from "../src/lib/format.ts";

function row(overrides: Partial<DashboardRow> = {}): DashboardRow {
  return {
    call_id: "CALL-0001",
    started_at: "2026-01-15T10:00:00.000Z",
    ended_at: "2026-01-15T10:02:00.000Z",
    customer_intent: "ORDER_STATUS",
    order_id: "ORD-101",
    resolution_status: "RESOLVED",
    language: "English",
    customer_sentiment: "NEUTRAL",
    handed_off_to_human: false,
    cancelled: false,
    reply_ms: [],
    followed_up_at: null,
    ...overrides,
  };
}

// --- small statistics -------------------------------------------------------------------------------------------
test("median: the middle value, or the mean of the two middle ones, ignoring bad numbers", () => {
  assert.equal(median([3, 1, 2]), 2);
  assert.equal(median([4, 1, 3, 2]), 2.5);
  assert.equal(median([900]), 900);
  assert.equal(median([1, Number.NaN, 3, Number.POSITIVE_INFINITY]), 2);
  assert.equal(median([]), null);
});

test("mean and share", () => {
  assert.equal(mean([60, 120]), 90);
  assert.equal(mean([]), null);
  assert.equal(mean([Number.NaN]), null);
  assert.equal(share(1, 4), 0.25);
  assert.equal(share(0, 4), 0);
  assert.equal(share(3, 0), null);
});

test("call length is end minus start in seconds, and null when it cannot be known", () => {
  assert.equal(callSeconds(row()), 120);
  assert.equal(callSeconds(row({ ended_at: null })), null);
  assert.equal(callSeconds(row({ started_at: null })), null);
  assert.equal(callSeconds(row({ ended_at: "2026-01-15T09:00:00.000Z" })), null); // ends before it starts
  assert.equal(callSeconds(row({ ended_at: "nonsense" })), null);
});

// --- the cards ---------------------------------------------------------------------------------------------------
test("the cards are worked out from the rows", () => {
  const rows = [
    row({ call_id: "CALL-0001", resolution_status: "RESOLVED", reply_ms: [1000, 3000] }),
    row({ call_id: "CALL-0002", resolution_status: "RESOLVED", cancelled: true, reply_ms: [2000], ended_at: "2026-01-15T10:04:00.000Z" }),
    row({ call_id: "CALL-0003", resolution_status: "HANDED_OFF", handed_off_to_human: true, ended_at: "2026-01-15T10:00:30.000Z" }),
    row({ call_id: "CALL-0004", resolution_status: "UNRESOLVED", reply_ms: [4000] }),
  ];
  const s = summarize(rows);
  assert.equal(s.calls, 4);
  assert.equal(s.resolved, 2);
  assert.equal(s.resolvedShare, 0.5);
  assert.equal(s.handedOff, 1);
  assert.equal(s.handedOffShare, 0.25);
  assert.equal(s.cancellations, 1);
  assert.equal(s.averageCallSeconds, (120 + 240 + 30 + 120) / 4);
  assert.equal(s.medianReplyMs, 2500); // 1000, 2000, 3000, 4000
});

test("a handoff counts even if the resolution says something else, and the code case does not matter", () => {
  const s = summarize([
    row({ handed_off_to_human: true, resolution_status: "RESOLVED" }),
    row({ handed_off_to_human: false, resolution_status: "handed_off" }),
    row({ resolution_status: "resolved" }),
  ]);
  assert.equal(s.handedOff, 2);
  assert.equal(s.resolved, 2);
});

test("with no calls every card is empty rather than zero or NaN", () => {
  const s = summarize([]);
  assert.deepEqual(s, {
    calls: 0,
    resolved: 0,
    resolvedShare: null,
    handedOff: 0,
    handedOffShare: null,
    cancellations: 0,
    averageCallSeconds: null,
    medianReplyMs: null,
  });
});

test("calls with no reply times or no end time do not distort the averages", () => {
  const s = summarize([row({ reply_ms: [] }), row({ ended_at: null, reply_ms: [500] })]);
  assert.equal(s.averageCallSeconds, 120);
  assert.equal(s.medianReplyMs, 500);
});

// --- the charts --------------------------------------------------------------------------------------------------
test("countBy: most common first, ties alphabetical, missing values are UNKNOWN, shares add up to 1", () => {
  const rows = [
    row({ customer_intent: "CANCEL_ORDER" }),
    row({ customer_intent: "ORDER_STATUS" }),
    row({ customer_intent: "ORDER_STATUS" }),
    row({ customer_intent: null }),
    row({ customer_intent: "DAMAGED_ITEM" }),
  ];
  const slices = countBy(rows, (r) => r.customer_intent);
  assert.deepEqual(
    slices.map((s) => [s.key, s.count]),
    [["ORDER_STATUS", 2], ["CANCEL_ORDER", 1], ["DAMAGED_ITEM", 1], ["UNKNOWN", 1]],
  );
  assert.ok(Math.abs(slices.reduce((sum, s) => sum + s.share, 0) - 1) < 1e-9);
  assert.equal(slices[0].share, 0.4);
  assert.deepEqual(countBy([], (r) => r.language), []);
});

test("dayKey uses the manager's own day", () => {
  // 23:30 UTC on 14 Jan is already 15 Jan in India (UTC+5:30, offset -330)
  assert.equal(dayKey("2026-01-14T23:30:00.000Z", -330), "2026-01-15");
  assert.equal(dayKey("2026-01-14T23:30:00.000Z", 0), "2026-01-14");
  assert.equal(dayKey("2026-01-15T02:00:00.000Z", 300), "2026-01-14"); // New York in winter: UTC-5
  assert.equal(dayKey("nonsense", 0), null);
});

test("calls per day: oldest first, a zero for quiet days, seven days for 7d", () => {
  const now = new Date("2026-01-15T12:00:00.000Z");
  const rows = [
    row({ started_at: "2026-01-15T09:00:00.000Z" }),
    row({ started_at: "2026-01-15T11:00:00.000Z" }),
    row({ started_at: "2026-01-12T09:00:00.000Z" }),
    row({ started_at: null }),
  ];
  const days = callsPerDay(rows, "7d", now, 0);
  assert.equal(days.length, 7);
  assert.equal(days[0].day, "2026-01-09");
  assert.equal(days[6].day, "2026-01-15");
  assert.deepEqual(days.map((d) => d.count), [0, 0, 0, 1, 0, 0, 2]);
});

test("calls per day: today is one day, and the manager's timezone decides which day a call is on", () => {
  const now = new Date("2026-01-15T20:00:00.000Z"); // 16 Jan, 01:30 in India
  const rows = [row({ started_at: "2026-01-15T19:00:00.000Z" })]; // 16 Jan, 00:30 in India
  assert.deepEqual(callsPerDay(rows, "today", now, -330), [{ day: "2026-01-16", count: 1 }]);
  assert.deepEqual(callsPerDay(rows, "today", now, 0), [{ day: "2026-01-15", count: 1 }]);
});

test("calls per day: all time runs from the first call, at least 7 days and at most 60", () => {
  const now = new Date("2026-03-01T12:00:00.000Z");
  assert.equal(callsPerDay([], "all", now, 0).length, 7);
  const ten = callsPerDay([row({ started_at: "2026-02-20T09:00:00.000Z" })], "all", now, 0);
  assert.equal(ten.length, 10);
  assert.equal(ten[0].day, "2026-02-20");
  assert.equal(ten[0].count, 1);
  const old = callsPerDay([row({ started_at: "2025-06-01T09:00:00.000Z" })], "all", now, 0);
  assert.equal(old.length, 60);
  assert.equal(old[59].day, "2026-03-01");
});

// --- date ranges -------------------------------------------------------------------------------------------------
test("range start: today is the manager's midnight, 7 days is a week back, all has no start", () => {
  const now = new Date("2026-01-15T20:00:00.000Z");
  assert.equal(rangeStart("all", now, 0), null);
  assert.equal(rangeStart("7d", now, 0)?.toISOString(), "2026-01-08T20:00:00.000Z");
  assert.equal(rangeStart("today", now, 0)?.toISOString(), "2026-01-15T00:00:00.000Z");
  // India: it is already 16 Jan there, so today began at 15 Jan 18:30 UTC
  assert.equal(rangeStart("today", now, -330)?.toISOString(), "2026-01-15T18:30:00.000Z");
  // New York: it is 15 Jan 15:00 there, so today began at 05:00 UTC
  assert.equal(rangeStart("today", now, 300)?.toISOString(), "2026-01-15T05:00:00.000Z");
});

test("a range or filter from the address bar is checked", () => {
  assert.equal(parseRange("today"), "today");
  assert.equal(parseRange("all"), "all");
  assert.equal(parseRange("yesterday"), "7d");
  assert.equal(parseRange(null), "7d");
  assert.equal(parseReason("cancel_order"), "CANCEL_ORDER");
  assert.equal(parseReason("Cancel Order"), "CANCEL_ORDER");
  for (const bad of ["", null, "x'; drop table calls", "A".repeat(41), "CANCEL1"]) assert.equal(parseReason(bad), null, String(bad));
  const now = new Date("2026-01-15T12:00:00.000Z");
  assert.equal(parseSince("2026-01-15T00:00:00Z", now), "2026-01-15T00:00:00.000Z");
  for (const bad of ["", "yesterday", null, "2026-01-30T00:00:00Z", "1999-01-01T00:00:00Z", "x".repeat(50)]) {
    assert.equal(parseSince(bad, now), null, String(bad));
  }
});

// --- the follow-up list --------------------------------------------------------------------------------------------
test("a call needs follow-up when it was handed off, is unresolved, or ended negative, and says why", () => {
  assert.deepEqual(followUpReasons(row()), []);
  assert.deepEqual(followUpReasons(row({ handed_off_to_human: true })), ["Handed to a person"]);
  assert.deepEqual(followUpReasons(row({ resolution_status: "UNRESOLVED" })), ["Unresolved"]);
  assert.deepEqual(followUpReasons(row({ customer_sentiment: "NEGATIVE" })), ["Negative sentiment"]);
  assert.deepEqual(
    followUpReasons(row({ handed_off_to_human: true, resolution_status: "UNRESOLVED", customer_sentiment: "NEGATIVE" })),
    ["Handed to a person", "Unresolved", "Negative sentiment"],
  );
  assert.deepEqual(followUpReasons(row({ resolution_status: "ABANDONED" })), []);
});

test("the follow-up list is newest first, carries order and time, and keeps followed-up calls flagged", () => {
  const list = followUps([
    row({ call_id: "CALL-0001", started_at: "2026-01-15T09:00:00.000Z" }),
    row({ call_id: "CALL-0002", started_at: "2026-01-15T10:00:00.000Z", customer_sentiment: "NEGATIVE", order_id: "ORD-103" }),
    row({ call_id: "CALL-0003", started_at: "2026-01-15T11:00:00.000Z", handed_off_to_human: true, followed_up_at: "2026-01-15T12:00:00.000Z" }),
    row({ call_id: "CALL-0004", started_at: "2026-01-15T08:00:00.000Z", resolution_status: "UNRESOLVED", order_id: null }),
  ]);
  assert.deepEqual(list.map((i) => i.call_id), ["CALL-0003", "CALL-0002", "CALL-0004"]);
  assert.equal(list[0].followed_up_at, "2026-01-15T12:00:00.000Z");
  assert.equal(list[1].order_id, "ORD-103");
  assert.equal(list[1].started_at, "2026-01-15T10:00:00.000Z");
  assert.equal(list[2].order_id, null);
});

// --- reading a database row -----------------------------------------------------------------------------------------
test("a database row is cleaned: codes upper-cased, language title-cased, bad reply times dropped", () => {
  const r = toDashboardRow({
    call_id: "CALL-0009",
    started_at: new Date("2026-01-15T10:00:00Z"),
    ended_at: "2026-01-15T10:01:00Z",
    customer_intent: "cancel_order",
    order_id: "ORD-103",
    resolution_status: "resolved",
    language: "hinglish",
    customer_sentiment: "Negative",
    handed_off_to_human: false,
    cancelled: true,
    reply_ms: [1200, "x", -5, 900.5, null],
    followed_up_at: null,
  });
  assert.equal(r.customer_intent, "CANCEL_ORDER");
  assert.equal(r.resolution_status, "RESOLVED");
  assert.equal(r.language, "Hinglish");
  assert.equal(r.customer_sentiment, "NEGATIVE");
  assert.deepEqual(r.reply_ms, [1200, 900.5]);
  assert.equal(r.started_at, "2026-01-15T10:00:00.000Z");
  assert.equal(r.cancelled, true);
  const bare = toDashboardRow({ call_id: "CALL-0001" });
  assert.deepEqual(bare.reply_ms, []);
  assert.equal(bare.customer_intent, null);
  assert.equal(bare.cancelled, false);
});

test("numbers are shown the way the cards print them", () => {
  assert.equal(formatPercent(0.4286), "43%");
  assert.equal(formatPercent(0), "0%");
  assert.equal(formatPercent(null), "-");
  assert.equal(formatDuration(125), "2m 05s");
  assert.equal(formatDuration(42.4), "42s");
  assert.equal(formatDuration(60), "1m 00s");
  assert.equal(formatDuration(null), "-");
});