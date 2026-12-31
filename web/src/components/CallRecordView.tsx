"use client";
import { useState } from "react";
import { type CallDetail, label, recordJson } from "@/lib/callRecord";
import { formatClock, formatDay, formatSeconds } from "@/lib/format";
const TABS = ["Transcript", "Tools", "JSON"] as const;
type Tab = (typeof TABS)[number];
// Aria's goal is to start replying in under 2 seconds, so slower replies are marked.
const SLOW_MS = 2000;
/** One finished call: its labels at the top, then Transcript, Tools and JSON tabs. Used on the call screen and in /admin. */
export function CallRecordView({ detail }: { detail: CallDetail }) {
  const [tab, setTab] = useState<Tab>("Transcript");
  const { record } = detail;
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="space-y-2 border-b border-stone-100 px-5 py-3">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="font-mono text-sm font-semibold text-stone-900">{record.call_id}</span>
          <Badge tone={record.resolution_status === "RESOLVED" ? "good" : record.handed_off_to_human ? "warn" : "plain"}>
            {label(record.resolution_status)}
          </Badge>
          <Badge>{label(record.customer_intent)}</Badge>
          <Badge>{label(record.customer_sentiment)}</Badge>
          <Badge>{record.language ?? "-"}</Badge>
          {detail.ended_at === null && (
            <span title="Only the handoff was saved for this call, not its transcript.">
              <Badge>handoff only</Badge>
            </span>
          )}
          {detail.ended_at !== null && detail.analysis_status === "pending" && <Badge tone="warn">labels pending</Badge>}
          {detail.analysis_status === "fallback" && (
            <span title="The model's answer was missing or not usable, so some labels were worked out by the code.">
              <Badge tone="warn">some labels automatic</Badge>
            </span>
          )}
        </div>
        <p className="text-sm text-stone-700">{record.call_summary ?? "No summary yet."}</p>
        <p className="text-xs text-stone-500">
          {formatDay(detail.started_at) ?? "-"}
          {record.order_id && ` · ${record.order_id}`}
          {record.customer_verified ? " · verified" : " · not verified"}
        </p>
      </div>
      <div role="tablist" aria-label="Call record" className="flex gap-1 border-b border-stone-100 px-4 pt-2">
        {TABS.map((name) => (
          <button
            key={name}
            type="button"
            role="tab"
            aria-selected={tab === name}
            onClick={() => setTab(name)}
            className={`rounded-t-lg px-3 py-1.5 text-sm font-medium ${
              tab === name ? "bg-stone-100 text-stone-900" : "text-stone-500 hover:text-stone-800"
            }`}
          >
            {name}
            {name === "Tools" && ` (${record.tools_used.length})`}
          </button>
        ))}
      </div>
      <div role="tabpanel" className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
        {tab === "Transcript" && <TranscriptTab detail={detail} />}
        {tab === "Tools" && <ToolsTab detail={detail} />}
        {tab === "JSON" && (
          <pre className="whitespace-pre-wrap break-words rounded-xl bg-stone-50 p-4 font-mono text-xs leading-relaxed text-stone-800 ring-1 ring-stone-200">
            {recordJson(record)}
          </pre>
        )}
      </div>
    </div>
  );
}
function Badge({ children, tone = "plain" }: { children: React.ReactNode; tone?: "plain" | "good" | "warn" }) {
  const styles = {
    plain: "bg-stone-100 text-stone-700 ring-stone-200",
    good: "bg-emerald-50 text-emerald-800 ring-emerald-200",
    warn: "bg-amber-50 text-amber-900 ring-amber-200",
  };
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${styles[tone]}`}>{children}</span>
  );
}
function TranscriptTab({ detail }: { detail: CallDetail }) {
  if (detail.transcript.length === 0) return <p className="text-sm text-stone-500">No words were recorded for this call.</p>;
  return (
    <ul className="flex flex-col gap-3">
      {detail.transcript.map((line, index) => {
        const mine = line.role === "caller";
        return (
          <li key={index} className={`flex flex-col ${mine ? "items-end" : "items-start"}`}>
            <span className="mb-0.5 text-xs font-medium text-stone-500">{mine ? "Caller" : "Aria"}</span>
            <p
              className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2 text-[15px] leading-snug ${
                mine ? "rounded-br-sm bg-emerald-700 text-white" : "rounded-bl-sm bg-stone-100 text-stone-900"
              }`}
            >
              {line.text}
            </p>
            <span className="mt-0.5 flex gap-3 text-xs text-stone-500">
              <span>{formatClock(Date.parse(line.timestamp))}</span>
              {typeof line.response_ms === "number" && (
                <span className={line.response_ms > SLOW_MS ? "font-medium text-amber-700" : ""}>
                  replied in {formatSeconds(line.response_ms)}
                </span>
              )}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
function ToolsTab({ detail }: { detail: CallDetail }) {
  const tools = detail.record.tools_used;
  if (tools.length === 0) return <p className="text-sm text-stone-500">Aria used no tools in this call.</p>;
  return (
    <ol className="flex flex-col gap-3">
      {tools.map((entry, index) => (
        <li key={index} className="rounded-xl bg-stone-50 p-3 ring-1 ring-stone-200">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <span className="font-mono text-sm font-semibold text-stone-900">{entry.tool}</span>
            <span className="text-xs text-stone-500">
              {formatClock(Date.parse(entry.called_at))} · {Math.round(entry.duration_ms)} ms
            </span>
          </div>
          <p className="mt-1 text-sm text-stone-700">
            Result: <span className="font-medium">{entry.result_status}</span>
          </p>
          <details className="mt-1 text-xs text-stone-600">
            <summary className="cursor-pointer select-none">Arguments and result</summary>
            <pre className="mt-1 whitespace-pre-wrap break-words font-mono">
              {JSON.stringify({ arguments: entry.arguments, result: entry.result }, null, 2)}
            </pre>
          </details>
        </li>
      ))}
    </ol>
  );
}