"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { BTN_SECONDARY } from "@/components/AdminUi";
import { CallRecordView } from "@/components/CallRecordView";
import { type CallDetail, isCallId, isFinal } from "@/lib/callRecord";
import { setFollowUp } from "@/lib/followUp";
import { formatDay } from "@/lib/format";

const POLL_EVERY_MS = 2_000;
const POLL_FOR_MS = 30_000; // a call opened right after it ended may still be waiting for the model's labels

type Loaded = { callId: string; detail: CallDetail | null; error: string | null };

/** One call in full: outcome and summary, transcript, tools, and JSON. */
export function AdminCall() {
  const params = useParams<{ callId: string }>();
  const callId = params.callId;
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  useEffect(() => {
    if (!isCallId(callId)) return;
    const controller = new AbortController();
    const openedAt = Date.now();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const response = await fetch(`/api/calls/${callId}`, { cache: "no-store", signal: controller.signal });
        const body = await response.json().catch(() => ({}));
        if (response.status === 404) return setLoaded({ callId, detail: null, error: "There is no call with this ID." });
        if (!response.ok) throw new Error(body.error ?? "failed");
        const detail = body as CallDetail;
        setLoaded({ callId, detail, error: null });
        const waiting = !isFinal(detail.analysis_status) && detail.ended_at !== null;
        if (waiting && Date.now() - openedAt < POLL_FOR_MS) timer = setTimeout(load, POLL_EVERY_MS);
      } catch {
        if (!controller.signal.aborted) setLoaded({ callId, detail: null, error: "Could not load this call. Try again." });
      }
    }
    void load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [callId]);

  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const state = loaded?.callId === callId ? loaded : null;

  async function toggleFollowUp(detail: CallDetail) {
    setSaving(true);
    setSaveError(null);
    try {
      const at = await setFollowUp(detail.record.call_id, !detail.followed_up_at);
      setLoaded((previous) => (previous?.detail ? { ...previous, detail: { ...previous.detail, followed_up_at: at } } : previous));
    } catch {
      setSaveError("Could not save that. Try again.");
    } finally {
      setSaving(false);
    }
  }

  const error = isCallId(callId) ? (state?.error ?? null) : "That is not a call ID. They look like CALL-0001.";

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link href="/admin/calls" className={BTN_SECONDARY}>
            <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="m15 18-6-6 6-6" />
            </svg>
            All calls
          </Link>
          <h2 className="text-base font-medium text-stone-900">
            Call {isCallId(callId) ? <span className="font-mono">{callId}</span> : ""}
          </h2>
        </div>

        {state?.detail && (
          <button
            type="button"
            disabled={saving}
            onClick={() => toggleFollowUp(state.detail as CallDetail)}
            className={BTN_SECONDARY}
          >
            {state.detail.followed_up_at
              ? `Followed up ${formatDay(state.detail.followed_up_at) ?? ""} (undo)`
              : "Mark followed up"}
          </button>
        )}
      </div>

      {saveError && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-900">
          {saveError}
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-900">
          {error}
        </p>
      )}
      {!error && !state && <p className="text-sm text-stone-600">Loading call...</p>}

      {state?.detail && <CallRecordView detail={state.detail} />}
    </div>
  );
}
