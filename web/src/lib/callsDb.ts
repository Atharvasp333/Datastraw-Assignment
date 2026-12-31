import type { getSql } from "@/lib/db";
import { type CallDetail, type CallListItem, toDetail, toListItem } from "@/lib/callRecord";
type Sql = ReturnType<typeof getSql>;
export const LIST_LIMIT = 100;
/** The most recent calls, newest first, without their transcripts. */
export async function listCalls(sql: Sql): Promise<CallListItem[]> {
  const rows = await sql`
    SELECT call_id, started_at, ended_at, customer_intent, order_id, resolution_status, language,
           customer_sentiment, handed_off_to_human, analysis_status
    FROM calls
    ORDER BY started_at DESC, call_id DESC
    LIMIT ${LIST_LIMIT}`;
  return rows.map(toListItem);
}
/** One call in full, or null. `callId` must already be checked with isCallId. */
export async function getCall(sql: Sql, callId: string): Promise<CallDetail | null> {
  const rows = await sql`
    SELECT call_id, started_at, ended_at, customer_intent, order_id, customer_verified, resolution_status,
           tools_used, handed_off_to_human, language, customer_sentiment, voice_settings, call_summary,
           transcript, analysis_status
    FROM calls WHERE call_id = ${callId}`;
  return rows.length ? toDetail(rows[0]) : null;
}
/** The call that was held in this LiveKit room, or null if it has not been saved (yet). */
export async function findCallByRoom(sql: Sql, room: string): Promise<CallDetail | null> {
  const rows = await sql`
    SELECT call_id, started_at, ended_at, customer_intent, order_id, customer_verified, resolution_status,
           tools_used, handed_off_to_human, language, customer_sentiment, voice_settings, call_summary,
           transcript, analysis_status
    FROM calls WHERE room_name = ${room}
    ORDER BY started_at DESC LIMIT 1`;
  return rows.length ? toDetail(rows[0]) : null;
}