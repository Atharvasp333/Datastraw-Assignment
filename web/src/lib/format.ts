const rupees = new Intl.NumberFormat("en-IN");

export const formatRupees = (value: number) => `₹${rupees.format(value)}`;

export const formatClock = (ms: number) =>
  new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });

export const formatSeconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

export function formatDay(iso: string | null): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleString([], { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

const REASONS: Record<string, string> = {
  damaged_item: "Damaged item",
  caller_requested_human: "Caller asked for a person",
  not_covered: "Question not covered by policy",
  verification_failed: "Could not verify the caller",
  system_error: "Order system problem",
};

export const formatReason = (reason: string) => REASONS[reason] ?? reason.replaceAll("_", " ");
