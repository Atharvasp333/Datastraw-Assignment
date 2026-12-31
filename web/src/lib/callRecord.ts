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
const list = <T>(value: unknown): T[] => (Array.isArray(value) ? (value as T[]) : []);
const object = (value: unknown): Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
const status = (value: unknown): AnalysisStatus => (value === "done" || value === "fallback" ? value : "pending");
/** A database row (or a row as the API sent it) as a record. Missing or odd values become safe empty ones. */
export function toDetail(row: Row): CallDetail {
  return {
    record: {
      call_id: String(row.call_id),
      customer_intent: text(row.customer_intent),
      order_id: text(row.order_id),
      customer_verified: row.customer_verified === true,
      resolution_status: text(row.resolution_status),
      tools_used: list<ToolEntry>(row.tools_used),
      handed_off_to_human: row.handed_off_to_human === true,
      language: text(row.language),
      customer_sentiment: text(row.customer_sentiment),
      voice_settings: object(row.voice_settings),
      call_summary: text(row.call_summary),
    },
    transcript: list<TranscriptLine>(row.transcript),
    started_at: iso(row.started_at),
    ended_at: iso(row.ended_at),
    analysis_status: status(row.analysis_status),
  };
}
export function toListItem(row: Row): CallListItem {
  return {
    call_id: String(row.call_id),
    started_at: iso(row.started_at),
    ended_at: iso(row.ended_at),
    customer_intent: text(row.customer_intent),
    order_id: text(row.order_id),
    resolution_status: text(row.resolution_status),
    language: text(row.language),
    customer_sentiment: text(row.customer_sentiment),
    handed_off_to_human: row.handed_off_to_human === true,
    analysis_status: status(row.analysis_status),
  };
}
/** The JSON view: the eleven fields in order, nothing else (the transcript has its own tab). */
export function recordJson(record: CallRecord): string {
  const ordered = Object.fromEntries(RECORD_FIELDS.map((field) => [field, record[field]]));
  return JSON.stringify(ordered, null, 2);
}
const LABELS: Record<string, string> = {
  order_status: "Order status",
  cancel_order: "Cancel order",
  return_or_refund: "Return or refund",
  damaged_item: "Damaged item",
  shipping_info: "Shipping info",
  payment_info: "Payment info",
  product_question: "Product question",
  human_request: "Wants a person",
  other: "Other",
  handed_off: "Handed to a person",
};
/** "order_status" as "Order status". Unknown values are made readable, never hidden. */
export const label = (value: string | null): string =>
  value === null ? "-" : (LABELS[value] ?? value.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase()));