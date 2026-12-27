"use client";

import { HandoffCard } from "@/components/HandoffCard";
import { OrderCard } from "@/components/OrderCard";
import { StatusPill } from "@/components/StatusPill";
import { TestHelper } from "@/components/TestHelper";
import { Transcript } from "@/components/Transcript";
import { useCall } from "@/lib/useCall";

export function CallScreen() {
  const call = useCall();
  const inCall = call.phase === "connecting" || call.phase === "live";

  return (
    <div className="mx-auto flex h-dvh max-w-6xl flex-col gap-4 px-6 py-5">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-stone-900">Aura Skincare</h1>
          <p className="text-sm text-stone-500">Talk to Aria, our voice support assistant</p>
        </div>
        <StatusPill status={call.status} />
      </header>

      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <section className="flex min-h-0 flex-col rounded-2xl bg-white shadow-sm ring-1 ring-stone-200">
          <div className="flex items-center gap-3 border-b border-stone-100 px-5 py-3">
            {inCall ? (
              <button
                type="button"
                onClick={call.end}
                className="rounded-full bg-rose-600 px-5 py-2 text-sm font-semibold text-white transition hover:bg-rose-700"
              >
                End Call
              </button>
            ) : (
              <button
                type="button"
                onClick={call.start}
                className="rounded-full bg-emerald-700 px-5 py-2 text-sm font-semibold text-white transition hover:bg-emerald-800"
              >
                {call.phase === "ended" ? "Start a new call" : "Start Call"}
              </button>
            )}
            {call.audioBlocked && (
              <button
                type="button"
                onClick={call.enableAudio}
                className="rounded-full px-4 py-2 text-sm font-medium text-amber-800 ring-1 ring-amber-300 hover:bg-amber-50"
              >
                Click to hear Aria
              </button>
            )}
            <p className="ml-auto text-xs text-stone-500">Use Chrome. Echo cancellation and noise suppression are on.</p>
          </div>

          {call.notice && (
            <div
              role={call.notice.kind === "error" ? "alert" : "status"}
              className={`mx-5 mt-4 rounded-xl px-4 py-3 text-sm ring-1 ring-inset ${
                call.notice.kind === "error"
                  ? "bg-rose-50 text-rose-900 ring-rose-200"
                  : "bg-amber-50 text-amber-900 ring-amber-200"
              }`}
            >
              <p className="font-semibold">{call.notice.title}</p>
              <p className="mt-0.5">{call.notice.detail}</p>
            </div>
          )}

          <Transcript
            lines={call.lines}
            drafts={call.drafts}
            idleHint={
              call.phase === "idle"
                ? "Press Start Call and allow the microphone. Aria will greet you."
                : call.phase === "ended"
                  ? "The call has ended."
                  : "Connecting you to Aria..."
            }
          />
        </section>

        <aside className="flex min-h-0 flex-col gap-4 overflow-y-auto">
          <OrderCard order={call.order} />
          <HandoffCard handoff={call.handoff} />
          <TestHelper />
        </aside>
      </div>
    </div>
  );
}
