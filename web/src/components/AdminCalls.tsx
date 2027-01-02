"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  BTN_SECONDARY,
  CARD_SURFACE,
  FOCUS_RING,
  FOCUS_RING_INSET,
  QuietBadge,
  RangeFilter,
  resultBadgeTone,
  sentimentBadgeTone,
} from "@/components/AdminUi";
import { asCode, type CallListItem, label } from "@/lib/callRecord";
import { parseRange, parseReason, rangeStart, type Range } from "@/lib/dashboard";
import { formatDay } from "@/lib/format";

const ERRORS: Record<string, string> = {
  not_seeded: "The database is missing the call records columns. Run python scripts\\seed.py once (see docs/DEPLOY.md).",
  not_configured: "DATABASE_URL is missing on this server.",
};

const CORE_RESULTS = ["RESOLVED", "HANDED_OFF", "UNRESOLVED"] as const;

function effectiveResult(call: CallListItem): string | null {
  return asCode(call.handed_off_to_human ? "HANDED_OFF" : call.resolution_status);
}

/** The Calls tab: past calls, newest first. ?range=today|7d|all and ?reason=CANCEL_ORDER filter the list. */
export function AdminCalls() {
  const router = useRouter();
  const params = useSearchParams();
  // With no ?range the list shows every call (the dashboard's reason links always carry the range).
  const range: Range = params.has("range") ? parseRange(params.get("range")) : "all";
  const reason = parseReason(params.get("reason"));
  const [loaded, setLoaded] = useState<{ filter: string; calls: CallListItem[] } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [search, setSearch] = useState("");
  const [resultFilter, setResultFilter] = useState("");
  const [showHandoffsOnly, setShowHandoffsOnly] = useState(false);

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
        setProblem(ERRORS[error instanceof Error ? error.message : ""] ?? "Could not load calls. Check the database and try again.");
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

  const handoffOnlyCount = useMemo(
    () => (calls ? calls.filter((call) => call.ended_at === null).length : 0),
    [calls],
  );

  const recordCalls = useMemo(
    () => (calls ? (showHandoffsOnly ? calls : calls.filter((call) => call.ended_at !== null)) : null),
    [calls, showHandoffsOnly],
  );

  const resultOptions = useMemo(() => {
    const known = new Set<string>(CORE_RESULTS);
    if (recordCalls) {
      for (const call of recordCalls) {
        const code = effectiveResult(call);
        if (code) known.add(code);
      }
    }
    return [...known];
  }, [recordCalls]);

  const visibleCalls = useMemo(() => {
    if (!recordCalls) return null;
    const q = search.trim().toLowerCase();
    return recordCalls.filter((call) => {
      if (resultFilter && effectiveResult(call) !== resultFilter) return false;
      if (q) {
        const callMatch = call.call_id.toLowerCase().includes(q);
        const orderMatch = call.order_id?.toLowerCase().includes(q) ?? false;
        if (!callMatch && !orderMatch) return false;
      }
      return true;
    });
  }, [recordCalls, resultFilter, search]);

  function openRow(event: React.MouseEvent, callId: string) {
    if ((event.target as HTMLElement).closest("a, button")) return;
    if (window.getSelection()?.toString()) return;
    router.push(`/admin/${callId}`);
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:flex-wrap lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-2.5">
          <RangeFilter range={range} hrefFor={(value) => link({ range: value })} />

          <div className="relative min-w-[13rem] flex-1 sm:flex-initial">
            <svg
              viewBox="0 0 24 24"
              className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-stone-500"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <circle cx="11" cy="11" r="8" />
              <path d="m21 21-4.3-4.3" />
            </svg>
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search call or order ID"
              aria-label="Search by call or order ID"
              className={`h-8 w-full rounded-lg border border-stone-300 bg-white pl-8 pr-3 text-xs text-stone-900 placeholder:text-stone-500 focus:border-emerald-700 ${FOCUS_RING}`}
            />
          </div>

          <select
            aria-label="Filter by result"
            value={resultFilter}
            onChange={(event) => setResultFilter(event.target.value)}
            className={`h-8 rounded-lg border border-stone-300 bg-white px-2.5 text-xs font-medium text-stone-800 focus:border-emerald-700 ${FOCUS_RING}`}
          >
            <option value="">All results</option>
            {resultOptions.map((code) => (
              <option key={code} value={code}>
                {label(code)}
              </option>
            ))}
          </select>

          {reason && (
            <span className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-900">
              Reason: {label(reason)}
              <Link
                href={link({ reason: null })}
                aria-label="Clear reason filter"
                className={`rounded px-1 text-emerald-900 hover:bg-emerald-100 ${FOCUS_RING}`}
              >
                ×
              </Link>
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 sm:justify-end">
          <label
            className={`inline-flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1 text-xs font-medium text-stone-700 hover:bg-stone-100 ${FOCUS_RING_INSET}`}
          >
            <input
              type="checkbox"
              checked={showHandoffsOnly}
              onChange={(event) => setShowHandoffsOnly(event.target.checked)}
              className={`size-4 rounded border-stone-300 accent-emerald-700 ${FOCUS_RING}`}
            />
            <span>
              Show handoffs without a record
              {handoffOnlyCount > 0 && (
                <span className="ml-1 font-mono text-stone-600">({handoffOnlyCount})</span>
              )}
            </span>
          </label>

          <button type="button" onClick={refresh} className={BTN_SECONDARY}>
            Refresh
          </button>
        </div>
      </div>

      {problem && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-900">
          {problem}
        </p>
      )}

      {visibleCalls === null && !problem && <p className="text-sm text-stone-600">Loading calls...</p>}

      {visibleCalls && visibleCalls.length === 0 && (
        <div className={`${CARD_SURFACE} p-8 text-center`}>
          {calls && calls.length > 0 && recordCalls && recordCalls.length === 0 && !showHandoffsOnly ? (
            <>
              <p className="text-sm font-medium text-stone-900">No calls with a saved record in this period</p>
              <p className="mt-1 text-sm text-stone-600">
                There {handoffOnlyCount === 1 ? "is" : "are"} {handoffOnlyCount} handoff{handoffOnlyCount === 1 ? "" : "s"} without a record hidden.
              </p>
              <button type="button" onClick={() => setShowHandoffsOnly(true)} className={`${BTN_SECONDARY} mt-3`}>
                Show handoffs without a record
              </button>
            </>
          ) : (
            <>
              <p className="text-sm font-medium text-stone-900">
                {reason || range !== "all" || search || resultFilter
                  ? "No calls match these filters"
                  : "No calls yet. Make a call and it appears here."}
              </p>
              {(search || resultFilter) && (
                <button
                  type="button"
                  onClick={() => {
                    setSearch("");
                    setResultFilter("");
                  }}
                  className={`${BTN_SECONDARY} mt-3`}
                >
                  Clear search and result filter
                </button>
              )}
            </>
          )}
        </div>
      )}

      {visibleCalls && visibleCalls.length > 0 && (
        <>
          <div className={`hidden overflow-x-auto md:block ${CARD_SURFACE}`}>
            <table className="w-full text-left text-sm">
              <thead className="border-b border-stone-200 bg-stone-50/70 text-xs font-medium text-stone-600">
                <tr>
                  {["Call", "When", "About", "Result", "Mood", "Language", "Order"].map((name) => (
                    <th key={name} scope="col" className="px-4 py-2.5 font-medium">
                      {name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {visibleCalls.map((call) => {
                  const resultCode = effectiveResult(call);
                  const sentimentCode = asCode(call.customer_sentiment);
                  return (
                    <tr
                      key={call.call_id}
                      onClick={(event) => openRow(event, call.call_id)}
                      className="cursor-pointer transition-colors duration-150 hover:bg-stone-50 focus-within:bg-emerald-50/40 focus-within:ring-2 focus-within:ring-inset focus-within:ring-emerald-700"
                    >
                      <td className="px-4 py-2.5 font-mono text-xs font-medium">
                        <Link
                          href={`/admin/${call.call_id}`}
                          className="rounded text-emerald-800 hover:underline focus-visible:outline-none"
                        >
                          {call.call_id}
                        </Link>
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-xs tabular-nums text-stone-600">
                        {formatDay(call.started_at) ?? "-"}
                      </td>
                      <td className="px-4 py-2.5 text-stone-800">{label(call.customer_intent)}</td>
                      <td className="px-4 py-2.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <QuietBadge tone={resultBadgeTone(resultCode)} dot>
                            {label(resultCode)}
                          </QuietBadge>
                          {call.ended_at === null && (
                            <QuietBadge tone="neutral">Handoff only</QuietBadge>
                          )}
                          {call.ended_at !== null && call.analysis_status === "pending" && (
                            <QuietBadge tone="neutral">Labels pending</QuietBadge>
                          )}
                          {call.followed_up_at && (
                            <QuietBadge tone="positive">Followed up</QuietBadge>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-2.5">
                        <QuietBadge tone={sentimentBadgeTone(sentimentCode)} dot={sentimentCode === "POSITIVE" || sentimentCode === "NEGATIVE"}>
                          {label(sentimentCode)}
                        </QuietBadge>
                      </td>
                      <td className="px-4 py-2.5 text-stone-700">{call.language ?? "-"}</td>
                      <td className="px-4 py-2.5 font-mono text-xs text-stone-700">{call.order_id ?? "-"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <ul className="flex flex-col gap-2.5 md:hidden">
            {visibleCalls.map((call) => {
              const resultCode = effectiveResult(call);
              const sentimentCode = asCode(call.customer_sentiment);
              return (
                <li key={call.call_id}>
                  <Link
                    href={`/admin/${call.call_id}`}
                    className={`block ${CARD_SURFACE} p-3.5 transition-colors duration-150 hover:bg-stone-50 ${FOCUS_RING}`}
                  >
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="font-mono text-xs font-medium text-emerald-800">{call.call_id}</span>
                      <span className="text-xs tabular-nums text-stone-600">{formatDay(call.started_at) ?? "-"}</span>
                    </div>
                    <div className="mt-1 flex items-baseline justify-between gap-2 text-sm">
                      <span className="font-medium text-stone-900">{label(call.customer_intent)}</span>
                      <span className="font-mono text-xs text-stone-700">{call.order_id ?? "No order"}</span>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <QuietBadge tone={resultBadgeTone(resultCode)} dot>
                        {label(resultCode)}
                      </QuietBadge>
                      <QuietBadge tone={sentimentBadgeTone(sentimentCode)} dot={sentimentCode === "POSITIVE" || sentimentCode === "NEGATIVE"}>
                        {label(sentimentCode)}
                      </QuietBadge>
                      {call.language && <QuietBadge tone="neutral">{call.language}</QuietBadge>}
                      {call.ended_at === null && <QuietBadge tone="neutral">Handoff only</QuietBadge>}
                      {call.followed_up_at && <QuietBadge tone="positive">Followed up</QuietBadge>}
                    </div>
                  </Link>
                </li>
              );
            })}
          </ul>
        </>
      )}

      <p className="text-xs text-stone-600">
        There is no manager login. Anyone who knows the address can read these calls, so keep it to the demo.
      </p>
    </div>
  );
}
