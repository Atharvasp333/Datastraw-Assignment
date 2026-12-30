import type { StatusLabel } from "@/lib/useCall";

const STYLES: Record<StatusLabel, string> = {
  Ready: "bg-stone-100 text-stone-600 ring-stone-200",
  Connecting: "bg-amber-50 text-amber-800 ring-amber-200",
  "Waking Aria...": "bg-amber-50 text-amber-800 ring-amber-200",
  Listening: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  Thinking: "bg-sky-50 text-sky-800 ring-sky-200",
  Speaking: "bg-violet-50 text-violet-800 ring-violet-200",
  "Call ended": "bg-stone-200 text-stone-700 ring-stone-300",
};

const BUSY: StatusLabel[] = ["Connecting", "Waking Aria...", "Thinking"];

export function StatusPill({ status }: { status: StatusLabel }) {
  return (
    <span
      role="status"
      aria-live="polite"
      className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm font-medium ring-1 ring-inset ${STYLES[status]}`}
    >
      <span className={`size-2 rounded-full bg-current ${BUSY.includes(status) ? "animate-pulse" : ""}`} />
      {status}
    </span>
  );
}
