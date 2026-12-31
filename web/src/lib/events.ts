// What the agent sends over the "aura.events" topic. Mirrors agent/src/aura_agent/ui_events.py.

export type OrderCardData = {
  order_id: string;
  customer_name: string;
  item: string;
  value_inr: number;
  payment_method: string;
  status: string;
  carrier: string | null;
  tracking_id: string | null;
  note: string | null;
  ordered_at: string | null;
  expected_delivery_at: string | null;
  delivered_at: string | null;
};

export type HandoffCardData = {
  customer_name: string | null;
  order_id: string | null;
  reason: string;
  summary: string;
  verified: boolean;
  saved: boolean;
};

export type Provider = "stt" | "llm" | "tts";
/** Why the agent ended the call: the caller hung up, was silent, said goodbye, or something failed. */
export type EndReason = "ended" | "silence" | "goodbye" | "error";
const END_REASONS: readonly unknown[] = ["ended", "silence", "goodbye", "error"];

export type AuraEvent =
  | {
      type: "message";
      id: string;
      role: "user" | "aria";
      text: string;
      at: number;
      response_ms: number | null;
    }
  | { type: "order"; order: OrderCardData }
  | ({ type: "handoff" } & HandoffCardData)
  | { type: "call_ended"; reason: EndReason; provider?: Provider | null };

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null;

/** Parse one event. Returns null for anything that is not a well-formed event, so a bad message is ignored. */
export function parseEvent(raw: string): AuraEvent | null {
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isObject(value)) return null;

  switch (value.type) {
    case "message":
      if (
        typeof value.id === "string" &&
        (value.role === "user" || value.role === "aria") &&
        typeof value.text === "string" &&
        typeof value.at === "number"
      ) {
        return {
          type: "message",
          id: value.id,
          role: value.role,
          text: value.text,
          at: value.at,
          response_ms: typeof value.response_ms === "number" ? value.response_ms : null,
        };
      }
      return null;
    case "order":
      if (isObject(value.order) && typeof value.order.order_id === "string") {
        return { type: "order", order: value.order as OrderCardData };
      }
      return null;
    case "handoff":
      if (typeof value.reason === "string" && typeof value.summary === "string") {
        return {
          type: "handoff",
          customer_name: typeof value.customer_name === "string" ? value.customer_name : null,
          order_id: typeof value.order_id === "string" ? value.order_id : null,
          reason: value.reason,
          summary: value.summary,
          verified: value.verified === true,
          saved: value.saved !== false,
        };
      }
      return null;
    case "call_ended":
      if (END_REASONS.includes(value.reason)) {
        const provider = value.provider;
        return {
          type: "call_ended",
          reason: value.reason as EndReason,
          provider: provider === "stt" || provider === "llm" || provider === "tts" ? provider : null,
        };
      }
      return null;
    default:
      return null;
  }
}
