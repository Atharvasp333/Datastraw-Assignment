"use client";
import { useEffect, useRef, useState } from "react";
import {
  BTN_SECONDARY,
  CARD_SURFACE,
  FOCUS_RING,
  QuietBadge,
  resultBadgeTone,
  sentimentBadgeTone,
} from "@/components/AdminUi";
import { asCode, type CallDetail, label, recordJson } from "@/lib/callRecord";
import { callSeconds } from "@/lib/dashboard";
import { formatClock, formatDay, formatDuration, formatSeconds } from "@/lib/format";

// Aria's goal is to start replying in under 2 seconds, so slower replies are marked.
const SLOW_MS = 2000;

/** One finished call: outcome and summary first, then transcript, tools, and JSON with copy. */
export function CallRecordView({ detail }: { detail: CallDetail }) {
  const { record } = detail;
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");
  const copyTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  useEffect(() => () => clearTimeout(copyTimer.current), []);

  const jsonText = recordJson(record);
  const outcomeCode = asCode(record.handed_off_to_human ? "HANDED_OFF" : record.resolution_status);
  const moodCode = asCode(record.customer_sentiment);
  const durationSeconds = callSeconds({ started_at: detail.started_at, ended_at: detail.ended_at });

  async function copyJson() {
    clearTimeout(copyTimer.current);
    try {
      await navigator.clipboard.writeText(jsonText);
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
    copyTimer.current = setTimeout(() => setCopyState("idle"), 2000);
  }

  return (
    <div className="flex flex-col gap-4">
      <section aria-label="Outcome and summary" className={`${CARD_SURFACE} p-4 sm:p-5`}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-medium text-stone-900">Outcome and summary</h3>
          <div className="flex flex-wrap items-center gap-1.5">
            <QuietBadge tone={resultBadgeTone(outcomeCode)} dot>
              {label(outcomeCode)}
            </QuietBadge>
            <QuietBadge tone={sentimentBadgeTone(moodCode)} dot={moodCode === "POSITIVE" || moodCode === "NEGATIVE"}>
              Mood: {label(moodCode)}
            </QuietBadge>
            {detail.ended_at === null && (
              <span title="Only the handoff was saved for this call, not its transcript.">
                <QuietBadge tone="neutral">Handoff only</QuietBadge>
              </span>
            )}
            {detail.ended_at !== null && detail.analysis_status === "pending" && (
              <QuietBadge tone="neutral">Labels pending</QuietBadge>
            )}
            {detail.analysis_status === "fallback" && (
              <span title="The model's answer was missing or not usable, so some labels were worked out by the code.">
                <QuietBadge tone="neutral">Some labels automatic</QuietBadge>
              </span>
            )}
          </div>
        </div>

        <p className="mt-3 text-sm leading-relaxed text-stone-900 sm:text-[15px]">
          {record.call_summary ?? "No summary yet."}
        </p>

        <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2.5 border-t border-stone-100 pt-3 text-xs sm:grid-cols-3 lg:grid-cols-5">
          <Meta label="Reason" value={label(record.customer_intent)} />
          <Meta label="Order" value={record.order_id ?? "None"} mono />
          <Meta label="Verification" value={record.customer_verified ? "Verified" : "Not verified"} />
          <Meta label="Language" value={record.language ?? "-"} />
          <Meta
            label="Started"
            value={`${formatDay(detail.started_at) ?? "-"}${durationSeconds !== null ? ` · ${formatDuration(durationSeconds)}` : ""}`}
            tabular
          />
        </dl>
      </section>

      <section aria-label="Transcript" className={CARD_SURFACE}>
        <div className="flex items-baseline justify-between gap-2 border-b border-stone-100 px-4 py-3 sm:px-5">
          <h3 className="text-sm font-medium text-stone-900">Transcript</h3>
          <span className="font-mono text-xs tabular-nums text-stone-600">
            {detail.transcript.length} {detail.transcript.length === 1 ? "turn" : "turns"}
          </span>
        </div>
        <div className="px-4 py-4 sm:px-5">
          {detail.transcript.length === 0 ? (
            <p className="text-sm text-stone-600">No words were recorded for this call.</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {detail.transcript.map((line, index) => {
                const caller = line.role === "caller";
                return (
                  <li key={index} className={`flex flex-col ${caller ? "items-end" : "items-start"}`}>
                    <span className="mb-1 inline-flex items-center gap-1.5 text-xs font-medium text-stone-600">
                      {!caller && <span aria-hidden="true" className="size-1.5 rounded-full bg-emerald-700" />}
                      {caller ? "Caller" : "Aria"}
                    </span>
                    <p
                      className={`max-w-[90%] whitespace-pre-wrap rounded-xl border px-3.5 py-2.5 text-sm leading-relaxed text-stone-900 sm:max-w-[78%] sm:text-[15px] ${
                        caller
                          ? "rounded-tr-sm border-emerald-200/80 bg-emerald-50/60"
                          : "rounded-tl-sm border-stone-200 bg-stone-50"
                      }`}
                    >
                      {line.text}
                    </p>
                    <span className="mt-1 flex flex-wrap gap-3 font-mono text-[11px] tabular-nums text-stone-600">
                      <span>{formatClock(Date.parse(line.timestamp))}</span>
                      {typeof line.response_ms === "number" && (
                        <span className={line.response_ms > SLOW_MS ? "font-medium text-stone-900" : ""}>
                          replied in {formatSeconds(line.response_ms)}
                          {line.response_ms > SLOW_MS ? " (above 2 s)" : ""}
                        </span>
                      )}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </section>

      <section aria-label="Tools" className={CARD_SURFACE}>
        <div className="flex items-baseline justify-between gap-2 border-b border-stone-100 px-4 py-3 sm:px-5">
          <h3 className="text-sm font-medium text-stone-900">Tools</h3>
          <span className="font-mono text-xs tabular-nums text-stone-600">
            {record.tools_used.length} {record.tools_used.length === 1 ? "call" : "calls"}
          </span>
        </div>
        <div className="px-4 py-4 sm:px-5">
          {record.tools_used.length === 0 ? (
            <p className="text-sm text-stone-600">Aria used no tools in this call.</p>
          ) : (
            <ol className="flex flex-col gap-3">
              {record.tools_used.map((entry, index) => (
                <li key={index} className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-sm font-medium text-stone-900">{entry.tool}</span>
                      <QuietBadge tone="neutral">{entry.result_status}</QuietBadge>
                    </div>
                    <span className="font-mono text-xs tabular-nums text-stone-600">
                      {formatClock(Date.parse(entry.called_at))} · {Math.round(entry.duration_ms)} ms
                    </span>
                  </div>
                  <details className="mt-2 text-xs text-stone-700">
                    <summary className={`inline-block cursor-pointer select-none rounded px-1 py-0.5 font-medium text-stone-700 hover:text-stone-900 ${FOCUS_RING}`}>
                      Arguments and result
                    </summary>
                    <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-words rounded-md border border-stone-200 bg-white p-3 font-mono text-xs leading-relaxed text-stone-800">
                      {JSON.stringify({ arguments: entry.arguments, result: entry.result }, null, 2)}
                    </pre>
                  </details>
                </li>
              ))}
            </ol>
          )}
        </div>
      </section>

      <section aria-label="Record JSON" className={CARD_SURFACE}>
        <div className="flex items-center justify-between gap-2 border-b border-stone-100 px-4 py-3 sm:px-5">
          <h3 className="text-sm font-medium text-stone-900">Record JSON</h3>
          <div className="flex items-center gap-2">
            {copyState === "failed" && (
              <span role="status" className="text-xs text-rose-800">
                Could not copy
              </span>
            )}
            <button type="button" onClick={copyJson} className={BTN_SECONDARY}>
              {copyState === "copied" ? (
                <>
                  <svg viewBox="0 0 24 24" className="size-3.5 text-emerald-700" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M20 6 9 17l-5-5" />
                  </svg>
                  Copied
                </>
              ) : (
                <>
                  <svg viewBox="0 0 24 24" className="size-3.5 text-stone-600" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <rect width="14" height="14" x="8" y="8" rx="2" ry="2" />
                    <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
                  </svg>
                  Copy JSON
                </>
              )}
            </button>
          </div>
        </div>
        <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded-b-xl bg-stone-50/70 p-4 font-mono text-xs leading-relaxed text-stone-800 sm:p-5">
          {jsonText}
        </pre>
      </section>
    </div>
  );
}

function Meta({ label: name, value, mono = false, tabular = false }: { label: string; value: string; mono?: boolean; tabular?: boolean }) {
  return (
    <div>
      <dt className="text-stone-600">{name}</dt>
      <dd className={`mt-0.5 text-stone-900 ${mono ? "font-mono" : "font-medium"} ${tabular ? "tabular-nums" : ""}`}>{value}</dd>
    </div>
  );
}
