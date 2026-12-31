"use client";

import { CallRecordView } from "@/components/CallRecordView";
import { CallStage } from "@/components/CallStage";
import { HandoffCard } from "@/components/HandoffCard";
import { OrderCard } from "@/components/OrderCard";
import { SettingsPanel } from "@/components/SettingsPanel";
import { StatusPill } from "@/components/StatusPill";
import { TestHelper } from "@/components/TestHelper";
import { Transcript } from "@/components/Transcript";
import { useCall } from "@/lib/useCall";
import { useCallRecord } from "@/lib/useCallRecord";
import { useState } from "react";

export function CallScreen() {
  const call = useCall();
  // After the call, the saved record (written by the agent) replaces the live transcript.
  const saved = useCallRecord(call.roomName, call.phase === "ended");
  const [settingsOpen, setSettingsOpen] = useState(false);

  return (
    <div className="flex h-dvh">
    <div className="mx-auto flex h-dvh min-w-0 max-w-6xl flex-1 flex-col gap-3 px-6 py-4">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-stone-900">Aura Skincare</h1>
          <p className="text-sm text-stone-500">Talk to Aria, our voice support assistant. Use Chrome.</p>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setSettingsOpen((open) => !open)}
            aria-expanded={settingsOpen}
            className="flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-medium text-stone-700 ring-1 ring-stone-300 transition hover:bg-stone-50"
          >
            <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M4 7h10M18 7h2M4 17h2M10 17h10" />
              <circle cx="16" cy="7" r="2" />
              <circle cx="8" cy="17" r="2" />
            </svg>
            Settings
          </button>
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
          </section>

          {saved.detail ? (
            <section aria-label="Call record" className="flex min-h-0 flex-1 flex-col rounded-2xl bg-white shadow-sm ring-1 ring-stone-200">
              <CallRecordView detail={saved.detail} />
            </section>
          ) : (
            <section className="flex min-h-0 flex-1 flex-col rounded-2xl bg-white shadow-sm ring-1 ring-stone-200">
              <div className="flex items-center justify-between border-b border-stone-100 px-5 py-2.5">
                <h2 className="text-sm font-semibold text-stone-900">Transcript</h2>
                {saved.state === "waiting" && <span className="text-xs text-stone-500">Saving the call record...</span>}
                {saved.state === "missing" && <span className="text-xs text-stone-500">The call record was not saved.</span>}
                {saved.state === "error" && <span className="text-xs text-stone-500">Could not load the call record.</span>}
              </div>
              <Transcript
                lines={call.lines}
                drafts={call.drafts}
                idleHint={call.phase === "idle" ? "The conversation appears here." : "Waiting for the first words..."}
              />
            </section>
          )}
        </div>

        <aside className="flex min-h-0 flex-col gap-4 overflow-y-auto">
          <OrderCard order={call.order} />
          <HandoffCard handoff={call.handoff} />
          <TestHelper />
        </aside>
      </div>
    </div>
    {settingsOpen && <SettingsPanel onClose={() => setSettingsOpen(false)} />}
    </div>
  );
}
