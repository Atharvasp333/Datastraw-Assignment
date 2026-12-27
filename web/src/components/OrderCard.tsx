import { Card, Row } from "@/components/Card";
import { formatDay, formatRupees } from "@/lib/format";
import type { OrderCardData } from "@/lib/events";

const STATUS_STYLES: Record<string, string> = {
  Processing: "bg-sky-50 text-sky-800 ring-sky-200",
  Shipped: "bg-indigo-50 text-indigo-800 ring-indigo-200",
  "Out for Delivery": "bg-violet-50 text-violet-800 ring-violet-200",
  Delivered: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  Cancelled: "bg-rose-50 text-rose-800 ring-rose-200",
};

/** Shown only after Aria has checked the order ID and the last 4 phone digits. */
export function OrderCard({ order }: { order: OrderCardData | null }) {
  if (!order) {
    return (
      <Card title="Order">
        <p className="text-sm text-stone-500">Nothing yet. Order details appear here after Aria has verified the caller.</p>
      </Card>
    );
  }

  const expected = formatDay(order.expected_delivery_at);
  const delivered = formatDay(order.delivered_at);
  return (
    <Card
      title={`Order ${order.order_id}`}
      badge={
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${
            STATUS_STYLES[order.status] ?? "bg-stone-100 text-stone-700 ring-stone-200"
          }`}
        >
          {order.status}
        </span>
      }
    >
      <dl className="grid gap-1.5 text-sm">
        <Row label="Customer" value={order.customer_name} />
        <Row label="Item" value={order.item} />
        <Row label="Value" value={`${formatRupees(order.value_inr)} · ${order.payment_method}`} />
        {order.carrier && <Row label="Courier" value={`${order.carrier}${order.tracking_id ? ` ${order.tracking_id}` : ""}`} />}
        {delivered && <Row label="Delivered" value={delivered} />}
        {expected && !delivered && order.status !== "Cancelled" && <Row label="Expected" value={expected} />}
        {order.note && <Row label="Note" value={order.note} />}
      </dl>
    </Card>
  );
}
