"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import { BarList, DayBars } from "@/components/Charts";
import { label } from "@/lib/callRecord";
import { RANGES, RANGE_LABELS, callsPerDay, countBy, followUps, parseRange, summarize, type Range } from "@/lib/dashboard";
import { setFollowUp } from "@/lib/followUp";
import { formatClock, formatDay, formatDuration, formatPercent, formatSeconds } from "@/lib/format";
import { useDashboard } from "@/lib/useDashboard";

const SLOW_REPLY_MS = 2000; // Aria's target is to start replying in under 2 seconds
const SENTIMENT_TONES: Record<string, string> = { POSITIVE: "bg-emerald-600", NEUTRAL: "bg-stone-400", NEGATIVE: "bg-rose-500" };

/** The manager dashboard. Every number comes from the saved call records (lib/dashboard.ts). */
export function AdminDashboard() {
  const range = parseRange(useSearchParams().get("range"));
  const data = useDashboard(range);
  const [showDone, setShowDone] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const tz = typeof window === "undefined" ? 0 : new Date().getTimezoneOffset();
  const view = useMemo(() => {
    const now = new Date(data.updatedAt ?? 0);
    return {
      summary: summarize(data.rows),
      reasons: countBy(data.rows, (r) => r.customer_intent),
      languages: countBy(data.rows, (r) => r.language),
      sentiments: countBy(data.rows, (r) => r.customer_sentiment),
      days: data.updatedAt ? callsPerDay(data.rows, range, now, tz) : [],
      followUps: followUps(data.rows),
    };
  }, [data.rows, data.updatedAt, range, tz]);
  const open = view.followUps.filter((item) => !item.followed_up_at);
  const done = view.followUps.filter((item) => item.followed_up_at);
  const shown = showDone ? view.followUps : open;
  async function toggle(callId: string, markDone: boolean) {
    setBusy(callId);
    setProblem(null);
    try {
      data.markFollowedUp(callId, await setFollowUp(callId, markDone));
    } catch {
      setProblem("Could not save that. Try again.");
    } finally {
      setBusy(null);
    }
  }
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Date range" className="flex rounded-full bg-stone-100 p-0.5 text-sm">
          {RANGES.map((value: Range) => (
            <Link
              key={value}
              href={value === "7d" ? "/admin" : `/admin?range=${value}`}
              aria-current={range === value ? "true" : undefined}
              className={`rounded-full px-3 py-1 font-medium ${
                range === value ? "bg-white text-stone-900 shadow-sm" : "text-stone-600 hover:text-stone-900"
              }`}
            >
              {RANGE_LABELS[value]}
            </Link>
          ))}
        </div>
        <p role="status" className="text-xs text-stone-500">
          {data.updatedAt ? `Updated ${formatClock(data.updatedAt)}. Refreshes by itself.` : "Loading..."}
          <button type="button" onClick={data.reload} className="ml-2 underline">
            Refresh now
          </button>
        </p>
      </div>
      {data.error && (
        <p role="alert" className="rounded-xl bg-rose-50 px-4 py-2.5 text-sm text-rose-900 ring-1 ring-inset ring-rose-200">
          {data.stale ? `${data.error} These numbers are from the last time it worked.` : data.error}
          <button type="button" onClick={data.reload} className="ml-2 underline">
            Try again
          </button>
        </p>
      )}
      {data.status === "loading" && <p className="text-sm text-stone-500">Loading the dashboard...</p>}
      {data.status === "ready" && data.rows.length === 0 && (
        <div className="rounded-2xl bg-white p-8 text-center shadow-sm ring-1 ring-stone-200">
          <p className="font-medium text-stone-900">No calls in this period yet</p>
          <p className="mt-1 text-sm text-stone-500">
            Make a call from the customer view, or pick a longer period. The numbers appear here as soon as a call has ended.
          </p>
        </div>
      )}
      {data.status === "ready" && data.rows.length > 0 && (
        <>
          <section aria-label="Key numbers" className="grid grid-cols-2 gap-3 md:grid-cols-3">
            <Stat title="Calls handled" value={String(view.summary.calls)} note="calls with a saved record" />
            <Stat
              title="Resolved"
              value={formatPercent(view.summary.resolvedShare)}
              note={`${view.summary.resolved} of ${view.summary.calls} calls`}
            />
            <Stat
              title="Handed to a person"
              value={formatPercent(view.summary.handedOffShare)}
              note={`${view.summary.handedOff} of ${view.summary.calls} calls`}
            />
            <Stat title="Cancellations" value={String(view.summary.cancellations)} note="orders cancelled on a call" />
            <Stat title="Average call length" value={formatDuration(view.summary.averageCallSeconds)} note="from start to end of the call" />
            <Stat
              title="Median reply time"
              value={view.summary.medianReplyMs === null ? "-" : formatSeconds(view.summary.medianReplyMs)}
              note="Aria's target: under 2 s"
              warn={view.summary.medianReplyMs !== null && view.summary.medianReplyMs > SLOW_REPLY_MS}
            />
          </section>
          <div className="grid gap-4 md:grid-cols-2">
            <Panel title="Top call reasons" hint="Click a reason to see those calls.">
              <BarList
                items={view.reasons.map((s) => ({
                  ...s,
                  label: label(s.key),
                  href: s.key === "UNKNOWN" ? undefined : `/admin/calls?${new URLSearchParams({ range, reason: s.key })}`,
                }))}
              />
            </Panel>
            <Panel title="Calls per day">
              <DayBars days={view.days} />
            </Panel>
            <Panel title="Language mix">
              <BarList
                tone="bg-sky-500"
                items={view.languages.map((s) => ({ ...s, label: s.key === "UNKNOWN" ? "Unknown" : s.key }))}
              />
            </Panel>
            <Panel title="Caller sentiment">
              <BarList
                items={view.sentiments.map((s) => ({ ...s, label: label(s.key), tone: SENTIMENT_TONES[s.key] ?? "bg-stone-400" }))}
              />
            </Panel>
          </div>
          <section aria-label="Follow-up list" className="rounded-2xl bg-white shadow-sm ring-1 ring-stone-200">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-100 px-5 py-3">
              <div>
                <h2 className="text-sm font-semibold text-stone-900">Needs follow-up ({open.length})</h2>
                <p className="text-xs text-stone-500">Calls handed to a person, left unresolved, or that ended with a negative caller.</p>
              </div>
              {done.length > 0 && (
                <button type="button" onClick={() => setShowDone((v) => !v)} className="text-xs font-medium text-emerald-800 underline">
                  {showDone ? "Hide" : "Show"} {done.length} followed up
                </button>
              )}
            </div>
            {problem && (
              <p role="alert" className="mx-5 mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-900">
                {problem}
              </p>
            )}
            {shown.length === 0 ? (
              <p className="px-5 py-6 text-sm text-stone-500">
                {view.followUps.length === 0 ? "Nothing to follow up in this period." : "All of these are followed up."}
              </p>
            ) : (
              <ul className="divide-y divide-stone-100">
                {shown.map((item) => (
                  <li key={item.call_id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-3 text-sm">
                    <Link href={`/admin/${item.call_id}`} className="font-mono font-semibold text-emerald-800 hover:underline">
                      {item.call_id}
                    </Link>
                    <span className="flex flex-wrap gap-1.5">
                      {item.reasons.map((reason) => (
                        <span key={reason} className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-900 ring-1 ring-inset ring-amber-200">
                          {reason}
                        </span>
                      ))}
                    </span>
                    <span className="font-mono text-xs text-stone-600">{item.order_id ?? "no order"}</span>
                    <span className="text-xs text-stone-500">{formatDay(item.started_at) ?? "-"}</span>
                    <span className="ml-auto flex items-center gap-3">
                      <Link href={`/admin/${item.call_id}`} className="text-xs font-medium text-emerald-800 hover:underline">
                        Open call
                      </Link>
                      <button
                        type="button"
                        disabled={busy === item.call_id}
                        onClick={() => toggle(item.call_id, !item.followed_up_at)}
                        className="rounded-full px-3 py-1 text-xs font-medium ring-1 ring-stone-300 hover:bg-stone-50 disabled:opacity-50"
                      >
                        {item.followed_up_at ? "Followed up (undo)" : "Mark followed up"}
                      </button>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}

function Stat({ title, value, note, warn = false }: { title: string; value: string; note: string; warn?: boolean }) {
  return (
    <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
      <p className="text-xs font-medium uppercase tracking-wide text-stone-500">{title}</p>
      <p className={`mt-1 text-3xl font-semibold tabular-nums ${warn ? "text-amber-700" : "text-stone-900"}`}>{value}</p>
      <p className="mt-0.5 text-xs text-stone-500">{note}</p>
    </div>
  );
}

function Panel({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-stone-200">
      <h2 className="text-sm font-semibold text-stone-900">{title}</h2>
      {hint && <p className="mb-2 text-xs text-stone-500">{hint}</p>}
      <div className={hint ? "" : "mt-3"}>{children}</div>
    </section>
  );
}