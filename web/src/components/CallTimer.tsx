"use client";

import { useEffect, useState } from "react";

/** mm:ss, or h:mm:ss after an hour. */
export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(s / 3600);
  const minutes = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
  const rest = String(s % 60).padStart(2, "0");
  return hours > 0 ? `${hours}:${minutes}:${rest}` : `${minutes}:${rest}`;
}

/** Counts up from the moment Aria picked up. Stops when the call ends and keeps the final time on screen. */
export function CallTimer({ startedAt, endedAt }: { startedAt: number | null; endedAt: number | null }) {
  const [now, setNow] = useState(0);

  useEffect(() => {
    if (startedAt === null || endedAt !== null) return;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [startedAt, endedAt]);

  const seconds = startedAt === null ? 0 : ((endedAt ?? now) - startedAt) / 1000;
  return (
    <span aria-label="Call time" className="w-14 text-right font-mono text-sm tabular-nums text-stone-600">
      {formatDuration(seconds)}
    </span>
  );
}
