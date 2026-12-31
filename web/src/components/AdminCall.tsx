"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CallRecordView } from "@/components/CallRecordView";
import { type CallDetail, isCallId } from "@/lib/callRecord";
export function AdminCall() {
  const params = useParams<{ callId: string }>();
  const callId = params.callId;
  const [loaded, setLoaded] = useState<{ callId: string; detail: CallDetail | null; error: string | null } | null>(null);
  useEffect(() => {
    if (!isCallId(callId)) return;
    const controller = new AbortController();
    fetch(`/api/calls/${callId}`, { cache: "no-store", signal: controller.signal })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (response.status === 404) return setLoaded({ callId, detail: null, error: "There is no call with this ID." });
        if (!response.ok) throw new Error(body.error ?? "failed");
        setLoaded({ callId, detail: body as CallDetail, error: null });
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoaded({ callId, detail: null, error: "Could not load this call. Try again." });
      });
    return () => controller.abort();
  }, [callId]);
  const state = loaded?.callId === callId ? loaded : null;
  const error = isCallId(callId) ? (state?.error ?? null) : "That is not a call ID. They look like CALL-0001.";
  return (
    <main className="mx-auto flex h-dvh max-w-4xl flex-col gap-3 px-6 py-4">
      <header className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-stone-900">Call {isCallId(callId) ? callId : ""}</h1>
        <Link href="/admin" className="text-sm font-medium text-emerald-800 hover:underline">
          All calls
        </Link>
      </header>
      {error && (
        <p role="alert" className="rounded-xl bg-rose-50 px-4 py-2.5 text-sm text-rose-900 ring-1 ring-inset ring-rose-200">
          {error}
        </p>
      )}
      {!error && !state && <p className="text-sm text-stone-500">Loading...</p>}
      {state?.detail && (
        <section className="flex min-h-0 flex-1 flex-col rounded-2xl bg-white shadow-sm ring-1 ring-stone-200">
          <CallRecordView detail={state.detail} />
        </section>
      )}
    </main>
  );
}