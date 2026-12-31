"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { type CallListItem, label } from "@/lib/callRecord";
import { formatDay } from "@/lib/format";
export function AdminCalls() {
  const [calls, setCalls] = useState<CallListItem[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/calls", { cache: "no-store", signal: controller.signal })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.error ?? "failed");
        setCalls(body.calls as CallListItem[]);
        setProblem(null);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setProblem(
          error instanceof Error && error.message === "not_seeded"
            ? "The database has no call records table yet. Run python scripts\\seed.py in the agent folder."
            : "Could not load the calls. Check the database and try again.",
        );
      });
    return () => controller.abort();
  }, [version]);
  const refresh = useCallback(() => setVersion((current) => current + 1), []);
  return (
    <main className="mx-auto max-w-6xl px-6 py-6">
      <header className="mb-4 flex items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-stone-900">Calls</h1>
          <p className="text-sm text-stone-500">Every call Aria has taken, newest first. Open one to see it in full.</p>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <button
            type="button"
            onClick={refresh}
            className="rounded-full px-3 py-1 font-medium text-stone-700 ring-1 ring-stone-300 hover:bg-stone-50"
          >
            Refresh
          </button>
          <Link href="/" className="font-medium text-emerald-800 hover:underline">
            Back to the call screen
          </Link>
        </div>
      </header>
      {problem && (
        <p role="alert" className="mb-4 rounded-xl bg-rose-50 px-4 py-2.5 text-sm text-rose-900 ring-1 ring-inset ring-rose-200">
          {problem}
        </p>
      )}
      {calls === null && !problem && <p className="text-sm text-stone-500">Loading...</p>}
      {calls && calls.length === 0 && <p className="text-sm text-stone-500">No calls yet. Make a call and it appears here.</p>}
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
                    {label(call.handed_off_to_human ? "handed_off" : call.resolution_status)}
                    {call.ended_at === null ? (
                      <span className="ml-2 text-xs text-stone-500" title="Only the handoff was saved for this call, not its transcript.">
                        handoff only
                      </span>
                    ) : (
                      call.analysis_status === "pending" && <span className="ml-2 text-xs text-amber-700">labels pending</span>
                    )}
                  </td>
                  <td className="px-4 py-2.5">{call.customer_sentiment ?? "-"}</td>
                  <td className="px-4 py-2.5">{call.language ?? "-"}</td>
                  <td className="px-4 py-2.5 font-mono text-xs">{call.order_id ?? "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-4 text-xs text-stone-500">
        This page has no login. Anyone who knows the address can read these calls, so keep it to the demo.
      </p>
    </main>
  );
}