import Link from "next/link";

export type BarItem = { key: string; label: string; count: number; share: number; href?: string; tone?: string };

/** A horizontal bar for each value, longest first. A bar with an `href` is a link (used to filter the Calls tab). */
export function BarList({ items, tone = "bg-emerald-600" }: { items: BarItem[]; tone?: string }) {
  const max = Math.max(1, ...items.map((item) => item.count));
  return (
    <ul className="flex flex-col gap-2">
      {items.map((item) => {
        const row = (
          <>
            <span className="flex items-baseline justify-between gap-3 text-sm">
              <span className="truncate text-stone-800">{item.label}</span>
              <span className="shrink-0 tabular-nums text-stone-500">
                {item.count} · {Math.round(item.share * 100)}%
              </span>
            </span>
            <span className="mt-1 block h-2 rounded-full bg-stone-100">
              <span
                className={`block h-2 rounded-full ${item.tone ?? tone}`}
                style={{ width: `${Math.max(3, (item.count / max) * 100)}%` }}
              />
            </span>
          </>
        );
        return (
          <li key={item.key}>
            {item.href ? (
              <Link href={item.href} className="block rounded-lg px-1 py-0.5 hover:bg-stone-50" title="Show these calls">
                {row}
              </Link>
            ) : (
              <div className="px-1 py-0.5">{row}</div>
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

/** One column per day, with a zero for quiet days. */
export function DayBars({ days }: { days: Column[] }) {
  const max = Math.max(1, ...days.map((d) => d.count));
  const every = days.length > 14 ? Math.ceil(days.length / 7) : 1; // keep the labels readable
  return (
    <div className="flex h-40 items-end gap-1.5" role="list" aria-label="Calls per day">
      {days.map((d, index) => (
        <div key={d.day} role="listitem" className="flex h-full min-w-0 flex-1 flex-col justify-end text-center" title={`${dayLabel(d.day)}: ${d.count} calls`}>
          <span className="text-xs tabular-nums text-stone-500">{d.count}</span>
          <span
            className={`mx-auto mt-0.5 block w-full max-w-10 rounded-t ${d.count > 0 ? "bg-emerald-600" : "bg-stone-200"}`}
            style={{ height: `${d.count > 0 ? Math.max(4, (d.count / max) * 100) : 2}%` }}
          />
          <span className="mt-1 h-4 truncate text-[11px] text-stone-500">{index % every === 0 ? dayLabel(d.day) : ""}</span>
        </div>
      ))}
    </div>
  );
}