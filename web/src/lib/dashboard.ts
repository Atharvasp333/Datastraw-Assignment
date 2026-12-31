// Every number on the manager dashboard is worked out here, from stored call records and nothing else.
// Plain functions, no React and no database, so each calculation has a test (tests/dashboard.test.ts).
import { asCode } from "./callRecord.ts";

/** One saved call, reduced to what the dashboard needs. Only calls whose record was written (ended_at set) are used. */
export type DashboardRow = {
  call_id: string;
  started_at: string | null;
  ended_at: string | null;
  customer_intent: string | null;
  order_id: string | null;
  resolution_status: string | null;
  language: string | null;
  customer_sentiment: string | null;
  handed_off_to_human: boolean;
  /** True if the call used cancel_order and it answered "cancelled". */
  cancelled: boolean;
  /** Aria's response time for each of her replies in the call, in milliseconds. */
  reply_ms: number[];
  followed_up_at: string | null;
};

export type Range = "today" | "7d" | "all";
export const RANGES: readonly Range[] = ["today", "7d", "all"];
export const DEFAULT_RANGE: Range = "7d";
export const RANGE_LABELS: Record<Range, string> = { today: "Today", "7d": "7 days", all: "All time" };

const MINUTE_MS = 60_000;
const DAY_MS = 86_400_000;
export const MAX_DAYS_SHOWN = 60;

export const parseRange = (value: unknown): Range => (RANGES.includes(value as Range) ? (value as Range) : DEFAULT_RANGE);

/**
 * Where a range starts, or null for "all". `tzOffsetMinutes` is the browser's Date.getTimezoneOffset(), so
 * "today" is the manager's own day (in India it is -330). "7d" is the last seven days up to now.
 */
export function rangeStart(range: Range, now: Date, tzOffsetMinutes: number): Date | null {
  if (range === "all") return null;
  if (range === "7d") return new Date(now.getTime() - 7 * DAY_MS);
  const local = now.getTime() - tzOffsetMinutes * MINUTE_MS;
  const localMidnight = Math.floor(local / DAY_MS) * DAY_MS;
  return new Date(localMidnight + tzOffsetMinutes * MINUTE_MS);
}

/** The "since" a request may carry: an ISO moment not in the far future, as ISO text. null if it is empty or bad. */
export function parseSince(value: unknown, now: Date = new Date()): string | null {
  if (typeof value !== "string" || value === "" || value.length > 40) return null;
  const ms = Date.parse(value);
  if (Number.isNaN(ms) || ms > now.getTime() + DAY_MS || ms < Date.parse("2020-01-01")) return null;
  return new Date(ms).toISOString();
}

/** A reason filter from the address bar: a code like CANCEL_ORDER, or null. */
export function parseReason(value: unknown): string | null {
  const code = asCode(value);
  return code !== null && /^[A-Z_]{1,40}$/.test(code) ? code : null;
}

// --- small statistics -----------------------------------------------------------------------------------------
export function median(values: number[]): number | null {
  const sorted = values.filter((v) => Number.isFinite(v)).sort((a, b) => a - b);
  if (sorted.length === 0) return null;
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 1 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

export function mean(values: number[]): number | null {
  const good = values.filter((v) => Number.isFinite(v));
  return good.length === 0 ? null : good.reduce((sum, v) => sum + v, 0) / good.length;
}

/** count / total as 0 to 1, or null when there is nothing to divide by. */
export const share = (count: number, total: number): number | null => (total > 0 ? count / total : null);

/** How long a call lasted, in seconds. null if a time is missing or the end is before the start. */
export function callSeconds(row: Pick<DashboardRow, "started_at" | "ended_at">): number | null {
  if (!row.started_at || !row.ended_at) return null;
  const seconds = (Date.parse(row.ended_at) - Date.parse(row.started_at)) / 1000;
  return Number.isFinite(seconds) && seconds >= 0 ? seconds : null;
}

export const wasHandedOff = (row: DashboardRow) => row.handed_off_to_human || asCode(row.resolution_status) === "HANDED_OFF";

// --- the cards ------------------------------------------------------------------------------------------------
export type Summary = {
  calls: number;
  resolved: number;
  resolvedShare: number | null;
  handedOff: number;
  handedOffShare: number | null;
  cancellations: number;
  averageCallSeconds: number | null;
  medianReplyMs: number | null;
};

export function summarize(rows: DashboardRow[]): Summary {
  const total = rows.length;
  const resolved = rows.filter((r) => asCode(r.resolution_status) === "RESOLVED").length;
  const handedOff = rows.filter(wasHandedOff).length;
  return {
    calls: total,
    resolved,
    resolvedShare: share(resolved, total),
    handedOff,
    handedOffShare: share(handedOff, total),
    cancellations: rows.filter((r) => r.cancelled).length,
    averageCallSeconds: mean(rows.map(callSeconds).filter((s): s is number => s !== null)),
    medianReplyMs: median(rows.flatMap((r) => r.reply_ms)),
  };
}

// --- the charts -----------------------------------------------------------------------------------------------
export type Slice = { key: string; count: number; share: number };

/** Calls per value of one field (reason, language or sentiment), most common first. A missing value counts as UNKNOWN. */
export function countBy(rows: DashboardRow[], pick: (row: DashboardRow) => string | null): Slice[] {
  const counts = new Map<string, number>();
  for (const row of rows) {
    const key = pick(row) ?? "UNKNOWN";
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  return [...counts.entries()]
    .map(([key, count]) => ({ key, count, share: count / rows.length }))
    .sort((a, b) => b.count - a.count || a.key.localeCompare(b.key));
}

/** "2026-01-15": the manager's local calendar day of a moment. */
export function dayKey(iso: string, tzOffsetMinutes: number): string | null {
  const ms = Date.parse(iso);
  return Number.isNaN(ms) ? null : new Date(ms - tzOffsetMinutes * MINUTE_MS).toISOString().slice(0, 10);
}

export type DayCount = { day: string; count: number };

/**
 * Calls per local day, oldest first, with a zero for every day nobody called. "today" is one day, "7d" is the
 * last seven, "all" runs from the first call to today (at most the last 60 days, and at least 7).
 */
export function callsPerDay(rows: DashboardRow[], range: Range, now: Date, tzOffsetMinutes: number): DayCount[] {
  const counts = new Map<string, number>();
  for (const row of rows) {
    const day = row.started_at ? dayKey(row.started_at, tzOffsetMinutes) : null;
    if (day) counts.set(day, (counts.get(day) ?? 0) + 1);
  }
  const today = dayKey(now.toISOString(), tzOffsetMinutes) as string;
  let length = range === "today" ? 1 : 7;
  if (range === "all") {
    const first = [...counts.keys()].sort()[0];
    const span = first ? Math.round((Date.parse(today) - Date.parse(first)) / DAY_MS) + 1 : 0;
    length = Math.min(MAX_DAYS_SHOWN, Math.max(7, span));
  }
  const days: DayCount[] = [];
  for (let back = length - 1; back >= 0; back -= 1) {
    const day = new Date(Date.parse(today) - back * DAY_MS).toISOString().slice(0, 10);
    days.push({ day, count: counts.get(day) ?? 0 });
  }
  return days;
}

// --- the follow-up list ---------------------------------------------------------------------------------------
export type FollowUp = {
  call_id: string;
  started_at: string | null;
  order_id: string | null;
  reasons: string[];
  followed_up_at: string | null;
};

export const FOLLOW_UP_REASONS = {
  handedOff: "Handed to a person",
  unresolved: "Unresolved",
  negative: "Negative sentiment",
} as const;

/** Why a call needs a follow-up: it was handed to a person, left unresolved, or the caller ended unhappy. */
export function followUpReasons(row: DashboardRow): string[] {
  const reasons: string[] = [];
  if (wasHandedOff(row)) reasons.push(FOLLOW_UP_REASONS.handedOff);
  if (asCode(row.resolution_status) === "UNRESOLVED") reasons.push(FOLLOW_UP_REASONS.unresolved);
  if (asCode(row.customer_sentiment) === "NEGATIVE") reasons.push(FOLLOW_UP_REASONS.negative);
  return reasons;
}

/** Calls to follow up, newest first. Ones already marked as followed up stay in the list, flagged. */
export function followUps(rows: DashboardRow[]): FollowUp[] {
  return rows
    .map((row) => ({
      call_id: row.call_id,
      started_at: row.started_at,
      order_id: row.order_id,
      reasons: followUpReasons(row),
      followed_up_at: row.followed_up_at,
    }))
    .filter((item) => item.reasons.length > 0)
    .sort((a, b) => Date.parse(b.started_at ?? "") - Date.parse(a.started_at ?? "") || b.call_id.localeCompare(a.call_id));
}

/** A database row as a DashboardRow. Odd or missing values become safe ones. */
export function toDashboardRow(row: Record<string, unknown>): DashboardRow {
  const text = (value: unknown) => (value === null || value === undefined ? null : String(value));
  const iso = (value: unknown) => {
    if (value === null || value === undefined) return null;
    const date = value instanceof Date ? value : new Date(String(value));
    return Number.isNaN(date.getTime()) ? null : date.toISOString();
  };
  const replies = Array.isArray(row.reply_ms) ? row.reply_ms.filter((n): n is number => typeof n === "number" && Number.isFinite(n) && n >= 0) : [];
  const language = text(row.language)?.trim();
  return {
    call_id: String(row.call_id),
    started_at: iso(row.started_at),
    ended_at: iso(row.ended_at),
    customer_intent: asCode(row.customer_intent),
    order_id: text(row.order_id),
    resolution_status: asCode(row.resolution_status),
    language: language ? language.charAt(0).toUpperCase() + language.slice(1).toLowerCase() : null,
    customer_sentiment: asCode(row.customer_sentiment),
    handed_off_to_human: row.handed_off_to_human === true,
    cancelled: row.cancelled === true,
    reply_ms: replies,
    followed_up_at: iso(row.followed_up_at),
  };
}