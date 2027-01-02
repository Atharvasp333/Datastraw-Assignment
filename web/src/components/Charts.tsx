import Link from "next/link";
import { FOCUS_RING } from "@/components/AdminUi";

export type BarItem = { key: string; label: string; count: number; share: number; href?: string; tone?: string };

/** A horizontal bar for each value, longest first. A bar with an `href` is a link (used to filter the Calls tab). */
export function BarList({ items, tone = "bg-emerald-700" }: { items: BarItem[]; tone?: string }) {
  const max = Math.max(1, ...items.map((item) => item.count));
  return (
    <ul className="flex flex-col gap-2">
      {items.map((item) => {
        const row = (
          <>
            <span className="flex items-baseline justify-between gap-3 text-sm leading-5">
              <span className="truncate text-stone-800">{item.label}</span>
              <span className="shrink-0 font-mono text-xs tabular-nums text-stone-600">
                {item.count} · {Math.round(item.share * 100)}%
              </span>
            </span>
            <span className="mt-1 block h-1.5 rounded-full bg-stone-100">
              <span
                className={`block h-1.5 rounded-full ${item.tone ?? tone}`}
                style={{ width: `${Math.max(3, (item.count / max) * 100)}%` }}
              />
            </span>
          </>
        );
        return (
          <li key={item.key}>
            {item.href ? (
              <Link
                href={item.href}
                className={`-mx-1.5 block rounded-lg px-1.5 py-1 transition-colors duration-150 hover:bg-stone-50 ${FOCUS_RING}`}
                title="Show matching calls"
              >
                {row}
              </Link>
            ) : (
              <div className="py-0.5">{row}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

export type Column = { day: string; count: number };

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** "2026-01-15" as "15 Jan". */
export const dayLabel = (day: string) => `${Number(day.slice(8, 10))} ${MONTHS[Number(day.slice(5, 7)) - 1] ?? ""}`;

/**
 * Calls per day.
 * Keeps short windows (<= 7 days) aligned without printing "0" clutter on empty days;
 * for longer spans (> 7 days), shows only days with calls so empty stretches don't squeeze the chart.
 */
export function DayBars({ days }: { days: Column[] }) {
  const activeDays = days.filter((d) => d.count > 0);
  if (activeDays.length === 0) {
    return <p className="py-8 text-center text-xs text-stone-600">No dated calls in this period</p>;
  }

  const collapseEmpty = days.length > 7;
  const shown = collapseEmpty ? activeDays : days;
  const max = Math.max(1, ...shown.map((d) => d.count));
  const every = shown.length > 10 ? Math.ceil(shown.length / 7) : 1;

  return (
    <div>
      {collapseEmpty && (
        <p className="mb-2 text-xs text-stone-600">
          Showing {activeDays.length} {activeDays.length === 1 ? "day" : "days"} with calls
        </p>
      )}
      <div className="flex h-36 items-end gap-2 border-b border-stone-200 pb-0.5" role="list" aria-label="Calls per day">
        {shown.map((d) => (
          <div
            key={d.day}
            role="listitem"
            className="flex h-full min-w-0 flex-1 flex-col items-center justify-end"
            title={`${dayLabel(d.day)}: ${d.count} ${d.count === 1 ? "call" : "calls"}`}
          >
            {d.count > 0 ? (
              <>
                <span className="font-mono text-[11px] tabular-nums text-stone-600">{d.count}</span>
                <span
                  className="mt-1 block w-full max-w-9 rounded-t-sm bg-emerald-700 transition-opacity duration-150 hover:opacity-90"
                  style={{ height: `${Math.max(8, (d.count / max) * 82)}%` }}
                />
              </>
            ) : (
              <span aria-hidden="true" className="block h-0.5 w-full max-w-9 rounded-full bg-stone-200" />
            )}
          </div>
        ))}
      </div>
      <div className="mt-1.5 flex gap-2" aria-hidden="true">
        {shown.map((d, index) => (
          <span key={d.day} className="min-w-0 flex-1 truncate text-center font-mono text-[11px] text-stone-600">
            {index % every === 0 ? dayLabel(d.day) : ""}
          </span>
        ))}
      </div>
    </div>
  );
}
