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
/** 0.4286 as "43%". null (nothing to divide by) as "-". */
export const formatPercent = (value: number | null) => (value === null ? "-" : `${Math.round(value * 100)}%`);

/** 125 as "2m 05s" and 42 as "42s". null as "-". */
export function formatDuration(seconds: number | null): string {
  if (seconds === null) return "-";
  const whole = Math.round(seconds);
  const minutes = Math.floor(whole / 60);
  return minutes > 0 ? `${minutes}m ${String(whole % 60).padStart(2, "0")}s` : `${whole}s`;
}
