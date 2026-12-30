import { Card, Row } from "@/components/Card";
import type { HandoffCardData } from "@/lib/events";
import { formatReason } from "@/lib/format";

/** What a person taking over the call needs to know. Appears when Aria transfers the caller. */
export function HandoffCard({ handoff }: { handoff: HandoffCardData | null }) {
  if (!handoff) {
    return (
      <Card title="Handoff to a person">
        <p className="text-sm text-stone-500">Nothing yet. A summary appears here if Aria transfers the call.</p>
      </Card>
    );
  }

  return (
    <Card
      title="Handoff to a person"
      badge={
        <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800 ring-1 ring-inset ring-amber-200">
          {handoff.saved ? "Saved" : "Not saved"}
        </span>
      }
    >
      <dl className="grid gap-1.5 text-sm">
        <Row label="Customer" value={handoff.customer_name ?? "Not verified"} />
        <Row label="Order" value={handoff.order_id ?? "None"} />
        <Row label="Reason" value={formatReason(handoff.reason)} />
        <Row label="Summary" value={handoff.summary} />
      </dl>
      {!handoff.saved && (
        <p className="mt-3 text-xs text-amber-800">The order system was down, so these details were not stored.</p>
      )}
    </Card>
  );
}
