"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { BTN_SECONDARY, CARD_SURFACE, FOCUS_RING, QuietBadge, RangeFilter } from "@/components/AdminUi";
import { BarList, DayBars } from "@/components/Charts";
import { label } from "@/lib/callRecord";
import { callsPerDay, countBy, followUps, parseRange, summarize } from "@/lib/dashboard";
import { setFollowUp } from "@/lib/followUp";
import { formatClock, formatDay, formatDuration, formatPercent, formatSeconds } from "@/lib/format";
import { useDashboard } from "@/lib/useDashboard";

const SLOW_REPLY_MS = 2000; // Aria's target is to start replying in under 2 seconds
const SENTIMENT_TONES: Record<string, string> = {
  POSITIVE: "bg-emerald-700",
  NEUTRAL: "bg-stone-300",
  NEGATIVE: "bg-stone-700",
};

function reasonBadgeTone(reason: string): "attention" | "neutral" {
  return reason === "Handed to a person" || reason === "Unresolved" || reason === "Negative sentiment"
    ? "attention"
    : "neutral";
}

/** The manager dashboard. Every number comes from the saved call records (lib/dashboard.ts). */
export function AdminDashboard() {
  const range = parseRange(useSearchParams().get("range"));
  const data = useDashboard(range);
  const [showDone, setShowDone] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [summaries, setSummaries] = useState<Record<string, string | null>>({});
  const fetchedSummaries = useRef<Set<string>>(new Set());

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
  const shownIds = shown.map((item) => item.call_id).join(",");

  useEffect(() => {
    if (!shownIds) return;
    const missing = shownIds.split(",").filter((id) => !fetchedSummaries.current.has(id));
    if (missing.length === 0) return;

    const controller = new AbortController();
    void Promise.all(
      missing.map(async (id) => {
        try {
          const response = await fetch(`/api/calls/${id}`, { cache: "no-store", signal: controller.signal });
          if (!response.ok) return [id, null, false] as const;
          const body = (await response.json()) as { record?: { call_summary?: string | null } };
          return [id, body.record?.call_summary ?? null, true] as const;
        } catch {
          return [id, null, false] as const;
        }
      }),
    ).then((entries) => {
      if (controller.signal.aborted) return;
      const updates: Record<string, string | null> = {};
      for (const [id, summary, ok] of entries) {
        if (ok) {
          fetchedSummaries.current.add(id);
          updates[id] = summary;
        }
      }
      if (Object.keys(updates).length > 0) {
        setSummaries((previous) => ({ ...previous, ...updates }));
      }
    });

    return () => controller.abort();
  }, [shownIds]);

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

  const slowReply = view.summary.medianReplyMs !== null && view.summary.medianReplyMs > SLOW_REPLY_MS;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <RangeFilter range={range} hrefFor={(value) => (value === "7d" ? "/admin" : `/admin?range=${value}`)} />
        <div className="flex items-center gap-3">
          <p role="status" className="font-mono text-xs tabular-nums text-stone-600">
            {data.updatedAt ? `Updated ${formatClock(data.updatedAt)} · Auto-refresh 10s` : "Loading..."}
          </p>
          <button type="button" onClick={data.reload} className={BTN_SECONDARY}>
            Refresh
          </button>
        </div>
      </div>

      {data.error && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-900">
          {data.stale ? `${data.error} These numbers are from the last time it worked.` : data.error}
          <button type="button" onClick={data.reload} className={`ml-2 font-medium underline ${FOCUS_RING}`}>
            Try again
          </button>
        </p>
      )}

      {data.status === "loading" && <p className="text-sm text-stone-600">Loading dashboard...</p>}

      {data.status === "ready" && data.rows.length === 0 && (
        <div className={`${CARD_SURFACE} p-8 text-center`}>
          <p className="text-sm font-medium text-stone-900">No calls in this period yet</p>
          <p className="mt-1 text-sm text-stone-600">
            Make a call from the customer view, or pick a longer period. Numbers appear here once a call ends.
          </p>
        </div>
      )}

      {data.status === "ready" && data.rows.length > 0 && (
        <>
          <section aria-label="Headline numbers" className="space-y-2">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat title="Calls handled" value={String(view.summary.calls)} note="Saved call records" />
              <Stat
                title="Resolved"
                value={formatPercent(view.summary.resolvedShare)}
                note={`${view.summary.resolved} of ${view.summary.calls} calls`}
                accent
              />
              <Stat
                title="Handed to a person"
                value={formatPercent(view.summary.handedOffShare)}
                note={`${view.summary.handedOff} of ${view.summary.calls} calls`}
              />
              <Stat
                title="Median reply time"
                value={view.summary.medianReplyMs === null ? "-" : formatSeconds(view.summary.medianReplyMs)}
                note="Target under 2 s"
                warn={slowReply}
              />
            </div>

            <div className="flex flex-wrap items-center gap-x-6 gap-y-1 rounded-lg border border-stone-200/80 bg-stone-50 px-4 py-1.5 text-xs text-stone-600">
              <span>
                Cancellations{" "}
                <span className="ml-1 font-mono font-medium tabular-nums text-stone-900">{view.summary.cancellations}</span>{" "}
                <span className="text-stone-600">orders cancelled</span>
              </span>
              <span>
                Average call length{" "}
                <span className="ml-1 font-mono font-medium tabular-nums text-stone-900">
                  {formatDuration(view.summary.averageCallSeconds)}
                </span>{" "}
                <span className="text-stone-600">start to end</span>
              </span>
            </div>
          </section>

          <div className="grid gap-4 lg:grid-cols-[minmax(0,1.65fr)_minmax(0,1fr)] lg:items-start">
            <section aria-label="Follow-up list" className={CARD_SURFACE}>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-100 px-4 py-2.5">
                <div className="flex items-baseline gap-2">
                  <h2 className="text-sm font-medium text-stone-900">Needs follow-up</h2>
                  <span className="font-mono text-xs tabular-nums text-stone-600">{open.length}</span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="hidden text-xs text-stone-600 sm:inline">Handed off, unresolved, or negative</span>
                  {done.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setShowDone((v) => !v)}
                      className={`rounded-md px-2 py-0.5 text-xs font-medium text-emerald-800 hover:bg-emerald-50 ${FOCUS_RING}`}
                    >
                      {showDone ? "Hide" : "Show"} {done.length} followed up
                    </button>
                  )}
                </div>
              </div>

              {problem && (
                <p role="alert" className="mx-4 mt-2.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-900">
                  {problem}
                </p>
              )}

              {shown.length === 0 ? (
                <p className="px-4 py-6 text-sm text-stone-600">
                  {view.followUps.length === 0 ? "Nothing to follow up in this period" : "All items in this period are followed up"}
                </p>
              ) : (
                <ul className="divide-y divide-stone-100 lg:max-h-[252px] lg:overflow-y-auto">
                  {shown.map((item) => {
                    const hasLoadedSummary = Object.prototype.hasOwnProperty.call(summaries, item.call_id);
                    const summaryText = hasLoadedSummary ? summaries[item.call_id] : undefined;
                    return (
                      <li key={item.call_id} className="px-4 py-2.5 transition-colors duration-150 hover:bg-stone-50/70">
                        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5 text-sm">
                          <Link
                            href={`/admin/${item.call_id}`}
                            className={`rounded font-mono text-xs font-medium text-emerald-800 hover:underline ${FOCUS_RING}`}
                          >
                            {item.call_id}
                          </Link>
                          <span className="flex flex-wrap gap-1">
                            {item.reasons.map((reason) => (
                              <QuietBadge key={reason} tone={reasonBadgeTone(reason)} dot>
                                {reason}
                              </QuietBadge>
                            ))}
                          </span>
                          <span className="font-mono text-xs text-stone-700">{item.order_id ?? "No order"}</span>
                          <span className="text-xs tabular-nums text-stone-600">{formatDay(item.started_at) ?? "-"}</span>
                          <span className="ml-auto flex shrink-0 items-center gap-2">
                            <Link
                              href={`/admin/${item.call_id}`}
                              className={`rounded px-1.5 py-0.5 text-xs font-medium text-emerald-800 hover:bg-emerald-50 ${FOCUS_RING}`}
                            >
                              Open
                            </Link>
                            <button
                              type="button"
                              disabled={busy === item.call_id}
                              onClick={() => toggle(item.call_id, !item.followed_up_at)}
                              className={BTN_SECONDARY}
                            >
                              {item.followed_up_at ? "Followed up (undo)" : "Mark followed up"}
                            </button>
                          </span>
                        </div>
                        <p className="mt-1 truncate text-xs text-stone-600" title={summaryText ?? undefined}>
                          {summaryText === undefined
                            ? "Loading summary..."
                            : summaryText || "No summary recorded"}
                        </p>
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>

            <Panel title="Top call reasons" hint="Select a reason to filter Calls">
              <BarList
                items={view.reasons.map((s) => ({
                  ...s,
                  label: label(s.key),
                  href: s.key === "UNKNOWN" ? undefined : `/admin/calls?${new URLSearchParams({ range, reason: s.key })}`,
                }))}
              />
            </Panel>
          </div>

          <div className="grid gap-4 lg:grid-cols-12">
            <div className="lg:col-span-6">
              <Panel title="Calls per day">
                <DayBars days={view.days} />
              </Panel>
            </div>
            <div className="lg:col-span-3">
              <Panel title="Language mix">
                <BarList
                  tone="bg-stone-700"
                  items={view.languages.map((s) => ({ ...s, label: s.key === "UNKNOWN" ? "Unknown" : s.key }))}
                />
              </Panel>
            </div>
            <div className="lg:col-span-3">
              <Panel title="Caller sentiment">
                <BarList
                  items={view.sentiments.map((s) => ({
                    ...s,
                    label: label(s.key),
                    tone: SENTIMENT_TONES[s.key] ?? "bg-stone-400",
                  }))}
                />
              </Panel>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function Stat({
  title,
  value,
  note,
  accent = false,
  warn = false,
}: {
  title: string;
  value: string;
  note: string;
  accent?: boolean;
  warn?: boolean;
}) {
  return (
    <div className={`${CARD_SURFACE} px-4 py-3`}>
      <p className="text-xs font-medium text-stone-600">{title}</p>
      <div className="mt-1 flex items-baseline gap-2">
        <p
          className={`text-2xl font-medium leading-tight tracking-tight tabular-nums ${
            accent ? "text-emerald-800" : "text-stone-900"
          }`}
        >
          {value}
        </p>
        {warn && (
          <QuietBadge tone="attention" dot>
            Above target
          </QuietBadge>
        )}
      </div>
      <p className="mt-0.5 text-xs text-stone-600">{note}</p>
    </div>
  );
}

function Panel({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section className={`${CARD_SURFACE} p-4`}>
      <div className="mb-3 flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-medium text-stone-900">{title}</h2>
        {hint && <p className="text-xs text-stone-600">{hint}</p>}
      </div>
      {children}
    </section>
  );
}
