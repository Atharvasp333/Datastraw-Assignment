// The saved record of one call, as the web app reads it. Mirrors agent/src/aura_agent/call_record.py.
export type TranscriptLine = {
  role: "caller" | "aria";
  text: string;
  timestamp: string; // ISO, UTC
  response_ms: number | null;
};
export type ToolEntry = {
  tool: string;
  called_at: string;
  duration_ms: number;
  arguments: Record<string, unknown>;
  result_status: string;
  result: Record<string, unknown>;
};
/** The eleven fields of the record. This is exactly what the JSON view shows. */
export type CallRecord = {
  call_id: string;
  customer_intent: string | null;
  order_id: string | null;
  customer_verified: boolean;
  resolution_status: string | null;
  tools_used: ToolEntry[];
  handed_off_to_human: boolean;
  language: string | null;
  customer_sentiment: string | null;
  voice_settings: Record<string, unknown>;
  call_summary: string | null;
};
/** "pending": facts saved, the model's labels not in yet. "done": all labels from the model. "fallback": some come from code. */
export type AnalysisStatus = "pending" | "done" | "fallback";
export type CallDetail = {
  record: CallRecord;
  transcript: TranscriptLine[];
  started_at: string | null;
  ended_at: string | null;
  analysis_status: AnalysisStatus;
  /** When a manager marked this call as followed up, or null. */
  followed_up_at: string | null;
};
export type CallListItem = {
  call_id: string;
  started_at: string | null;
  ended_at: string | null;
  customer_intent: string | null;
  order_id: string | null;
  resolution_status: string | null;
  language: string | null;
  customer_sentiment: string | null;
  handed_off_to_human: boolean;
  analysis_status: AnalysisStatus;
  followed_up_at: string | null;
};
export const RECORD_FIELDS = [
  "call_id",
  "customer_intent",
  "order_id",
  "customer_verified",
  "resolution_status",
  "tools_used",
  "handed_off_to_human",
  "language",
  "customer_sentiment",
  "voice_settings",
  "call_summary",
] as const;
// Values from the address bar go into a query, so only these shapes are accepted.
export const isCallId = (value: unknown): value is string => typeof value === "string" && /^CALL-\d{4,}$/.test(value);
export const isRoomName = (value: unknown): value is string =>
  typeof value === "string" && /^[A-Za-z0-9_-]{1,64}$/.test(value);
export const isFinal = (status: AnalysisStatus) => status !== "pending";
type Row = Record<string, unknown>;
const text = (value: unknown): string | null => (value === null || value === undefined ? null : String(value));
const iso = (value: unknown): string | null => {
  if (value === null || value === undefined) return null;
  const date = value instanceof Date ? value : new Date(String(value));
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
};
/** "order status", "Order-Status" and "ORDER_STATUS" all become "ORDER_STATUS": the format of the record's codes. */
export const asCode = (value: unknown): string | null => {
  const raw = text(value)?.trim();
  return raw ? raw.replace(/[\s-]+/g, "_").toUpperCase() : null;
};
/** "hinglish" and "HINGLISH" become "Hinglish". */
const asTitle = (value: unknown): string | null => {
  const raw = text(value)?.trim();
  return raw ? raw.charAt(0).toUpperCase() + raw.slice(1).toLowerCase() : null;
};
const list = <T>(value: unknown): T[] => (Array.isArray(value) ? (value as T[]) : []);
const object = (value: unknown): Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
const status = (value: unknown): AnalysisStatus => (value === "done" || value === "fallback" ? value : "pending");
/** A database row (or a row as the API sent it) as a record. Missing or odd values become safe empty ones. */
export function toDetail(row: Row): CallDetail {
  return {
    record: {
      call_id: String(row.call_id),
      customer_intent: asCode(row.customer_intent),
      order_id: text(row.order_id),
      customer_verified: row.customer_verified === true,
      resolution_status: asCode(row.resolution_status),
      tools_used: list<ToolEntry>(row.tools_used),
      handed_off_to_human: row.handed_off_to_human === true,
      language: asTitle(row.language),
      customer_sentiment: asCode(row.customer_sentiment),
      voice_settings: object(row.voice_settings),
      call_summary: text(row.call_summary),
    },
    transcript: list<TranscriptLine>(row.transcript),
    started_at: iso(row.started_at),
    ended_at: iso(row.ended_at),
    analysis_status: status(row.analysis_status),
    followed_up_at: iso(row.followed_up_at),
  };
}
export function toListItem(row: Row): CallListItem {
  return {
    call_id: String(row.call_id),
    started_at: iso(row.started_at),
    ended_at: iso(row.ended_at),
    customer_intent: asCode(row.customer_intent),
    order_id: text(row.order_id),
    resolution_status: asCode(row.resolution_status),
    language: asTitle(row.language),
    customer_sentiment: asCode(row.customer_sentiment),
    handed_off_to_human: row.handed_off_to_human === true,
    analysis_status: status(row.analysis_status),
    followed_up_at: iso(row.followed_up_at),
  };
}
/** The JSON view: the eleven fields in order, nothing else (the transcript has its own tab). */
export function recordJson(record: CallRecord): string {
  const ordered = Object.fromEntries(RECORD_FIELDS.map((field) => [field, record[field]]));
  return JSON.stringify(ordered, null, 2);
}
const LABELS: Record<string, string> = {
  ORDER_STATUS: "Order status",
  CANCEL_ORDER: "Cancel order",
  RETURN_OR_REFUND: "Return or refund",
  DAMAGED_ITEM: "Damaged item",
  SHIPPING_INFO: "Shipping info",
  PAYMENT_INFO: "Payment info",
  PRODUCT_QUESTION: "Product question",
  HUMAN_REQUEST: "Wants a person",
  OTHER: "Other",
  HANDED_OFF: "Handed to a person",
};
/** "ORDER_STATUS" as "Order status". Unknown values are made readable, never hidden. */
export const label = (value: string | null): string => {
  const code = asCode(value);
  if (code === null) return "-";
  return LABELS[code] ?? code.replaceAll("_", " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());
};