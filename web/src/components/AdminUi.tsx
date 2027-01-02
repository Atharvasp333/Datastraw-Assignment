import Link from "next/link";
import { RANGES, RANGE_LABELS, type Range } from "@/lib/dashboard";

export const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-700 focus-visible:ring-offset-2 focus-visible:ring-offset-stone-50";

export const FOCUS_RING_INSET =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-emerald-700";

export const CARD_SURFACE = "rounded-xl border border-stone-200/90 bg-white shadow-[0_1px_2px_rgba(28,25,23,0.04)]";

export const BTN_SECONDARY = `inline-flex items-center justify-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-medium text-stone-800 transition-colors duration-150 ease-[cubic-bezier(0.22,1,0.36,1)] hover:bg-stone-100 hover:text-stone-900 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`;

export type BadgeTone = "neutral" | "positive" | "attention";

const BADGE_STYLES: Record<BadgeTone, string> = {
  neutral: "border-stone-200 bg-stone-100/80 text-stone-700",
  positive: "border-emerald-200/90 bg-emerald-50/70 text-emerald-900",
  attention: "border-stone-300 bg-stone-100 text-stone-900",
};

const DOT_STYLES: Record<BadgeTone, string> = {
  neutral: "bg-stone-400",
  positive: "bg-emerald-700",
  attention: "bg-stone-700",
};

/** Quiet hairline status/mood badge keeping green as the sole accent. */
export function QuietBadge({
  children,
  tone = "neutral",
  dot = false,
}: {
  children: React.ReactNode;
  tone?: BadgeTone;
  dot?: boolean;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-medium leading-4 ${BADGE_STYLES[tone]}`}
    >
      {dot && <span aria-hidden="true" className={`size-1.5 shrink-0 rounded-full ${DOT_STYLES[tone]}`} />}
      {children}
    </span>
  );
}

export function resultBadgeTone(code: string | null): BadgeTone {
  if (code === "RESOLVED") return "positive";
  if (code === "HANDED_OFF" || code === "UNRESOLVED") return "attention";
  return "neutral";
}

export function sentimentBadgeTone(code: string | null): BadgeTone {
  if (code === "POSITIVE") return "positive";
  if (code === "NEGATIVE") return "attention";
  return "neutral";
}

export function RangeFilter({ range, hrefFor }: { range: Range; hrefFor: (value: Range) => string }) {
  return (
    <div role="group" aria-label="Date range" className="inline-flex rounded-lg border border-stone-200 bg-stone-100/80 p-0.5">
      {RANGES.map((value) => {
        const active = range === value;
        return (
          <Link
            key={value}
            href={hrefFor(value)}
            aria-current={active ? "true" : undefined}
            className={`rounded-md px-3 py-1 text-xs font-medium transition-colors duration-150 ${FOCUS_RING_INSET} ${
              active
                ? "bg-white text-stone-900 shadow-[0_1px_2px_rgba(28,25,23,0.06)]"
                : "text-stone-600 hover:text-stone-900"
            }`}
          >
            {RANGE_LABELS[value]}
          </Link>
        );
      })}
    </div>
  );
}

