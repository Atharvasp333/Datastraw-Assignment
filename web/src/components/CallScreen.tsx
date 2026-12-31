"use client";
import { CallStage } from "@/components/CallStage";
import { HandoffCard } from "@/components/HandoffCard";
import { OrderCard } from "@/components/OrderCard";
import { StatusPill } from "@/components/StatusPill";
import { TestHelper } from "@/components/TestHelper";
import { Transcript } from "@/components/Transcript";
import { useCall } from "@/lib/useCall";
import { useCallRecord } from "@/lib/useCallRecord";

/** The customer's page: call controls, status, live transcript, order and handoff cards, and the test helper. */
export function CallScreen() {
  const call = useCall();
  // After the call the agent saves the record by itself. This only looks for it, to offer a link to it.
  const saved = useCallRecord(call.roomName, call.phase === "ended");
  const recordId = saved.detail?.record.call_id ?? null;
  return (
    <div className="mx-auto flex h-dvh min-w-0 max-w-6xl flex-col gap-3 px-6 py-4">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-stone-900">Aura Skincare</h1>
          <p className="text-sm text-stone-500">Talk to Aria, our voice support assistant. Use Chrome.</p>
        </div>
        <div className="flex items-center gap-3">
          {/* A new tab, so a call in progress keeps running while the manager changes settings. */}
          <a
            href="/admin"
            target="_blank"
            rel="noopener"
            className="rounded-full px-3 py-1 text-sm font-medium text-stone-700 ring-1 ring-stone-300 transition hover:bg-stone-50"
          >
            Manager view
          </a>
          <StatusPill status={call.status} />
        </div>
      </header>
      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex min-h-0 flex-col gap-3">
          <section className="shrink-0 rounded-2xl bg-white shadow-sm ring-1 ring-stone-200">
            {call.notice && (
              <div
                role={call.notice.kind === "error" ? "alert" : "status"}
                className={`mx-4 mt-4 rounded-xl px-4 py-2.5 text-sm ring-1 ring-inset ${
                  call.notice.kind === "error"
                    ? "bg-rose-50 text-rose-900 ring-rose-200"
                    : "bg-amber-50 text-amber-900 ring-amber-200"
                }`}
              >
                <p className="font-semibold">{call.notice.title}</p>
                <p className="mt-0.5">{call.notice.detail}</p>
              </div>
            )}
            <CallStage
              phase={call.phase}
              status={call.status}
              muted={call.muted}
              lines={call.lines}
              drafts={call.drafts}
              startedAt={call.startedAt}
              endedAt={call.endedAt}
              audioBlocked={call.audioBlocked}
              getLevel={call.getLevel}
              onStart={call.start}
              onEnd={call.end}
              onToggleMute={call.toggleMute}
              onEnableAudio={call.enableAudio}
            />
            {call.phase === "ended" && <RecordLink state={saved.state} callId={recordId} />}
          </section>
          <section className="flex min-h-0 flex-1 flex-col rounded-2xl bg-white shadow-sm ring-1 ring-stone-200">
            <h2 className="border-b border-stone-100 px-5 py-2.5 text-sm font-semibold text-stone-900">Transcript</h2>
            <Transcript
              lines={call.lines}
              drafts={call.drafts}
              idleHint={call.phase === "idle" ? "The conversation appears here." : "Waiting for the first words..."}
            />
          </section>
        </div>
        <aside className="flex min-h-0 flex-col gap-4 overflow-y-auto">
          <OrderCard order={call.order} />
          <HandoffCard handoff={call.handoff} />
          <TestHelper />
        </aside>
      </div>
    </div>
  );
}

/** After a call: a link to the saved record in the manager view (transcript, tools and JSON), in a new tab. */
function RecordLink({ state, callId }: { state: ReturnType<typeof useCallRecord>["state"]; callId: string | null }) {
  if (callId) {
    return (
      <div className="flex items-center justify-center gap-3 border-t border-stone-100 px-4 py-3 text-sm">
        <a
          href={`/admin/${callId}`}
          target="_blank"
          rel="noopener"
          className="rounded-full bg-emerald-700 px-4 py-1.5 font-medium text-white transition hover:bg-emerald-800"
        >
          View call record
        </a>
        <span className="text-stone-500">{callId} opens in the manager view.</span>
      </div>
    );
  }
  const text =
    state === "waiting"
      ? "Saving the call record..."
      : state === "missing"
        ? "The call record was not saved."
        : state === "error"
          ? "Could not look up the call record."
          : null;
  return text ? <p className="border-t border-stone-100 px-4 py-3 text-center text-sm text-stone-500">{text}</p> : null;
}