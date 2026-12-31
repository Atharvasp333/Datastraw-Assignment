import type { getSql } from "@/lib/db";
import { type CallDetail, type CallListItem, toDetail, toListItem } from "@/lib/callRecord";
import { type DashboardRow, toDashboardRow } from "@/lib/dashboard";

type Sql = ReturnType<typeof getSql>;
export const LIST_LIMIT = 100;
export const DASHBOARD_LIMIT = 2000;

export type CallFilter = {
  /** ISO moment: only calls that started at or after it. */
  since: string | null;
  /** A code like CANCEL_ORDER: only calls with this intent (whatever the case it was stored in). */
  reason: string | null;
};

/** The most recent calls, newest first, without their transcripts. */
export async function listCalls(sql: Sql, filter: CallFilter = { since: null, reason: null }): Promise<CallListItem[]> {
  const rows = await sql`
    SELECT call_id, started_at, ended_at, customer_intent, order_id, resolution_status, language,
           customer_sentiment, handed_off_to_human, analysis_status, followed_up_at
    FROM calls
    WHERE (${filter.since}::timestamptz IS NULL OR started_at >= ${filter.since}::timestamptz)
      AND (${filter.reason}::text IS NULL OR upper(customer_intent) = ${filter.reason}::text)
    ORDER BY started_at DESC, call_id DESC
    LIMIT ${LIST_LIMIT}`;
  return rows.map(toListItem);
}

/** One call in full, or null. `callId` must already be checked with isCallId. */
export async function getCall(sql: Sql, callId: string): Promise<CallDetail | null> {
  const rows = await sql`
    SELECT call_id, started_at, ended_at, customer_intent, order_id, customer_verified, resolution_status,
           tools_used, handed_off_to_human, language, customer_sentiment, voice_settings, call_summary,
           transcript, analysis_status, followed_up_at
    FROM calls WHERE call_id = ${callId}`;
  return rows.length ? toDetail(rows[0]) : null;
}

/** The call that was held in this LiveKit room, or null if it has not been saved (yet). */
export async function findCallByRoom(sql: Sql, room: string): Promise<CallDetail | null> {
  const rows = await sql`
    SELECT call_id, started_at, ended_at, customer_intent, order_id, customer_verified, resolution_status,
           tools_used, handed_off_to_human, language, customer_sentiment, voice_settings, call_summary,
           transcript, analysis_status, followed_up_at
    FROM calls WHERE room_name = ${room}
    ORDER BY started_at DESC LIMIT 1`;
  return rows.length ? toDetail(rows[0]) : null;
}

/**
 * What the dashboard is built from: one row per saved call (a call counts once its record was written, so
 * handoff-only rows without a transcript are left out). Two facts are worked out in the database so the
 * browser does not have to download every transcript: whether the call cancelled an order, and Aria's
 * response time for each reply.
 */
export async function dashboardRows(sql: Sql, since: string | null): Promise<DashboardRow[]> {
  const rows = await sql`
    SELECT call_id, started_at, ended_at, customer_intent, order_id, resolution_status, language,
           customer_sentiment, handed_off_to_human, followed_up_at,
           CASE WHEN jsonb_typeof(tools_used) = 'array' THEN EXISTS (
             SELECT 1 FROM jsonb_array_elements(tools_used) t
             WHERE t->>'tool' = 'cancel_order' AND t->>'result_status' = 'cancelled'
           ) ELSE FALSE END AS cancelled,
           CASE WHEN jsonb_typeof(transcript) = 'array' THEN COALESCE((
             SELECT jsonb_agg((l->>'response_ms')::float8)
             FROM jsonb_array_elements(transcript) l
             WHERE l->>'role' = 'aria' AND l->>'response_ms' IS NOT NULL
           ), '[]'::jsonb) ELSE '[]'::jsonb END AS reply_ms
    FROM calls
    WHERE ended_at IS NOT NULL
      AND (${since}::timestamptz IS NULL OR started_at >= ${since}::timestamptz)
    ORDER BY started_at DESC
    LIMIT ${DASHBOARD_LIMIT}`;
  return rows.map(toDashboardRow);
}

/** Mark a call as followed up (now), or clear the mark. Returns the new time, or undefined if there is no such call. */
export async function setFollowedUp(sql: Sql, callId: string, done: boolean): Promise<string | null | undefined> {
  const rows = await sql`
    UPDATE calls SET followed_up_at = CASE WHEN ${done}::boolean THEN now() ELSE NULL END
    WHERE call_id = ${callId}
    RETURNING followed_up_at`;
  if (rows.length === 0) return undefined;
  const at = rows[0].followed_up_at;
  return at ? new Date(at as string).toISOString() : null;
}