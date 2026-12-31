"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { type CallListItem, label } from "@/lib/callRecord";
import { RANGES, RANGE_LABELS, parseRange, parseReason, rangeStart, type Range } from "@/lib/dashboard";
import { formatDay } from "@/lib/format";

const ERRORS: Record<string, string> = {
  not_seeded: "The database is missing the call records columns. Run python scripts\\seed.py once (see docs/DEPLOY.md).",
  not_configured: "DATABASE_URL is missing on this server.",
};

/** The Calls tab: past calls, newest first. ?range=today|7d|all and ?reason=CANCEL_ORDER filter the list. */
export function AdminCalls() {
  const params = useSearchParams();
  // With no ?range the list shows every call (the dashboard's reason links always carry the range).
  const range: Range = params.has("range") ? parseRange(params.get("range")) : "all";
  const reason = parseReason(params.get("reason"));
  const [loaded, setLoaded] = useState<{ filter: string; calls: CallListItem[] } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const filter = `${range}|${reason ?? ""}`;
  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams();
    const since = rangeStart(range, new Date(), new Date().getTimezoneOffset());
    if (since) query.set("since", since.toISOString());
    if (reason) query.set("reason", reason);
    fetch(`/api/calls?${query}`, { cache: "no-store", signal: controller.signal })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.error ?? "failed");
        setLoaded({ filter, calls: body.calls as CallListItem[] });
        setProblem(null);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setProblem(ERRORS[error instanceof Error ? error.message : ""] ?? "Could not load the calls. Check the database and try again.");
      });
    return () => controller.abort();
  }, [range, reason, filter, version]);
  const refresh = useCallback(() => setVersion((current) => current + 1), []);
  const calls = loaded?.filter === filter ? loaded.calls : null; // a refresh keeps the old list until the new one arrives
  const link = (next: { range?: Range; reason?: string | null }) => {
    const query = new URLSearchParams();
    query.set("range", next.range ?? range);
    const nextReason = next.reason === undefined ? reason : next.reason;
    if (nextReason) query.set("reason", nextReason);
    return `/admin/calls?${query}`;
  };
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <div role="group" aria-label="Date range" className="flex rounded-full bg-stone-100 p-0.5 text-sm">
            {RANGES.map((value) => (
              <Link
                key={value}
                href={link({ range: value })}
                aria-current={range === value ? "true" : undefined}
                className={`rounded-full px-3 py-1 font-medium ${
                  range === value ? "bg-white text-stone-900 shadow-sm" : "text-stone-600 hover:text-stone-900"
                }`}
              >
                {RANGE_LABELS[value]}
              </Link>
            ))}
          </div>
          {reason && (
            <span className="flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-1 text-sm text-emerald-900 ring-1 ring-inset ring-emerald-200">
              Reason: {label(reason)}
              <Link href={link({ reason: null })} aria-label="Clear the reason filter" className="font-semibold hover:underline">
                x
              </Link>
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={refresh}
          className="rounded-full px-3 py-1 text-sm font-medium text-stone-700 ring-1 ring-stone-300 hover:bg-stone-50"
        >
          Refresh
        </button>
      </div>
      {problem && (
        <p role="alert" className="mb-4 rounded-xl bg-rose-50 px-4 py-2.5 text-sm text-rose-900 ring-1 ring-inset ring-rose-200">
          {problem}
        </p>
      )}
      {calls === null && !problem && <p className="text-sm text-stone-500">Loading...</p>}
      {calls && calls.length === 0 && (
        <p className="rounded-2xl bg-white p-8 text-center text-sm text-stone-500 shadow-sm ring-1 ring-stone-200">
          {reason || range !== "all" ? "No calls match this filter." : "No calls yet. Make a call and it appears here."}
        </p>
      )}
      {calls && calls.length > 0 && (
        <div className="overflow-x-auto rounded-2xl bg-white shadow-sm ring-1 ring-stone-200">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-stone-100 text-xs uppercase tracking-wide text-stone-500">
              <tr>
                {["Call", "When", "About", "Result", "Mood", "Language", "Order"].map((name) => (
                  <th key={name} scope="col" className="px-4 py-2.5 font-medium">
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {calls.map((call) => (
                <tr key={call.call_id} className="hover:bg-stone-50">
                  <td className="px-4 py-2.5 font-mono font-semibold">
                    <Link href={`/admin/${call.call_id}`} className="text-emerald-800 hover:underline">
                      {call.call_id}
                    </Link>
                  </td>
                  <td className="whitespace-nowrap px-4 py-2.5 text-stone-600">{formatDay(call.started_at) ?? "-"}</td>
                  <td className="px-4 py-2.5">{label(call.customer_intent)}</td>
                  <td className="px-4 py-2.5">
                    {label(call.handed_off_to_human ? "HANDED_OFF" : call.resolution_status)}
                    {call.ended_at === null ? (
                      <span className="ml-2 text-xs text-stone-500" title="Only the handoff was saved for this call, not its transcript.">
                        handoff only
                      </span>
                    ) : (
                      call.analysis_status === "pending" && <span className="ml-2 text-xs text-amber-700">labels pending</span>
                    )}
                    {call.followed_up_at && <span className="ml-2 text-xs text-emerald-800">followed up</span>}
                  </td>
                  <td className="px-4 py-2.5">{label(call.customer_sentiment)}</td>
                  <td className="px-4 py-2.5">{call.language ?? "-"}</td>
                  <td className="px-4 py-2.5 font-mono text-xs">{call.order_id ?? "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-4 text-xs text-stone-500">
        There is no manager login. Anyone who knows the address can read these calls, so keep it to the demo.
      </p>
    </div>
  );
}