import assert from "node:assert/strict";
import { test } from "node:test";
import { RECORD_FIELDS, isCallId, isFinal, isRoomName, label, recordJson, toDetail, toListItem } from "../src/lib/callRecord.ts";
import { parseEvent } from "../src/lib/events.ts";

const ROW = {
  call_id: "CALL-0007",
  started_at: new Date("2026-01-15T12:00:00Z"),
  ended_at: "2026-01-15T12:03:00.000Z",
  customer_intent: "order_status", // an older record, saved in lower case: it is shown in the record format
  order_id: "ORD-101",
  customer_verified: true,
  resolution_status: "RESOLVED",
  tools_used: [{ tool: "get_order_details", called_at: "2026-01-15T12:01:00Z", duration_ms: 12, arguments: {}, result_status: "verified", result: {} }],
  handed_off_to_human: false,
  language: "Hinglish",
  customer_sentiment: "POSITIVE",
  voice_settings: { speed: 1, tone: "Friendly", reply_length: "Short" },
  call_summary: "Asked where the serum is.",
  transcript: [{ role: "caller", text: "hi", timestamp: "2026-01-15T12:00:01.000+00:00", response_ms: null }],
  analysis_status: "done",
  room_name: "call-abc12345",
  phone: "9876543210", // a column that is not part of the record must never leak into it
};

test("the JSON view has exactly the eleven record fields, in order, and no transcript", () => {
  const parsed = JSON.parse(recordJson(toDetail(ROW).record));
  assert.deepEqual(Object.keys(parsed), [...RECORD_FIELDS]);
  assert.equal(Object.keys(parsed).length, 11);
  assert.equal(parsed.call_id, "CALL-0007");
  assert.equal(parsed.tools_used.length, 1);
  assert.deepEqual(parsed.voice_settings, { speed: 1, tone: "Friendly", reply_length: "Short" });
  assert.ok(!("transcript" in parsed) && !("room_name" in parsed) && !("phone" in parsed));
});

test("a database row becomes a detail with ISO dates and the record's code format", () => {
  const detail = toDetail({ ...ROW, language: "hinglish", customer_sentiment: "positive", followed_up_at: "2026-01-16T09:00:00Z" });
  assert.equal(detail.record.customer_intent, "ORDER_STATUS");
  assert.equal(detail.record.resolution_status, "RESOLVED");
  assert.equal(detail.record.customer_sentiment, "POSITIVE");
  assert.equal(detail.record.language, "Hinglish");
  assert.equal(detail.followed_up_at, "2026-01-16T09:00:00.000Z");
  assert.equal(detail.started_at, "2026-01-15T12:00:00.000Z");
  assert.equal(detail.ended_at, "2026-01-15T12:03:00.000Z");
  assert.equal(detail.analysis_status, "done");
  assert.equal(detail.transcript.length, 1);
});

test("odd or missing values become safe empty ones", () => {
  const detail = toDetail({ call_id: "CALL-0001", tools_used: "oops", transcript: null, voice_settings: [], analysis_status: "weird", started_at: "not a date" });
  assert.deepEqual(detail.record.tools_used, []);
  assert.deepEqual(detail.transcript, []);
  assert.deepEqual(detail.record.voice_settings, {});
  assert.equal(detail.analysis_status, "pending");
  assert.equal(detail.started_at, null);
  assert.equal(detail.record.customer_verified, false);
  assert.equal(detail.record.customer_intent, null);
});

test("the list item has no transcript and no tool details", () => {
  const item = toListItem(ROW);
  assert.ok(!("transcript" in item) && !("tools_used" in item) && !("call_summary" in item));
  assert.equal(item.call_id, "CALL-0007");
  assert.equal(item.handed_off_to_human, false);
});

test("only well-formed call IDs and room names reach a query", () => {
  assert.ok(isCallId("CALL-0001") && isCallId("CALL-12345"));
  for (const bad of ["call-0001", "CALL-1", "CALL-0001; DROP TABLE calls", "CALL-0001 ", "", "../x", null, undefined, 5]) {
    assert.equal(isCallId(bad), false, String(bad));
  }
  assert.ok(isRoomName("call-ab12cd34"));
  for (const bad of ["", "a b", "x".repeat(65), "a'b", "a/b", "room;", null]) assert.equal(isRoomName(bad), false, String(bad));
});

test("pending is the only status that is not final", () => {
  assert.equal(isFinal("pending"), false);
  assert.equal(isFinal("done"), true);
  assert.equal(isFinal("fallback"), true);
});

test("labels are readable, and unknown values are still shown", () => {
  assert.equal(label("ORDER_STATUS"), "Order status");
  assert.equal(label("order_status"), "Order status");
  assert.equal(label("HANDED_OFF"), "Handed to a person");
  assert.equal(label("SOMETHING_NEW"), "Something new");
  assert.equal(label("NEUTRAL"), "Neutral");
  assert.equal(label(null), "-");
});

test("the screen understands why the agent ended the call, including a goodbye", () => {
  for (const reason of ["ended", "silence", "goodbye", "error"]) {
    assert.deepEqual(parseEvent(JSON.stringify({ type: "call_ended", reason })), { type: "call_ended", reason, provider: null });
  }
  assert.equal(parseEvent(JSON.stringify({ type: "call_ended", reason: "bye" })), null);
});