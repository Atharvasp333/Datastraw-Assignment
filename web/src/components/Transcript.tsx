"use client";

import { useEffect, useRef } from "react";

import { formatClock, formatSeconds } from "@/lib/format";
import type { Drafts, Line } from "@/lib/useCall";

// Aria's goal is to start replying in under 2 seconds, so slower replies are marked.
const SLOW_MS = 2000;

export function Transcript({ lines, drafts, idleHint }: { lines: Line[]; drafts: Drafts; idleHint: string }) {
  const end = useRef<HTMLDivElement>(null);
  const empty = lines.length === 0 && !drafts.user && !drafts.aria;

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [lines, drafts]);

  return (
    <div role="log" aria-label="Call transcript" className="flex-1 overflow-y-auto px-5 py-4">
      {empty && <p className="mt-10 text-center text-sm text-stone-500">{idleHint}</p>}
      <ul className="flex flex-col gap-3">
        {lines.map((line) => (
          <Bubble key={line.id} role={line.role} text={line.text}>
            <span>{formatClock(line.at)}</span>
            {line.responseMs !== null && (
              <span
                title="Time from the end of your sentence to the start of Aria's reply"
                className={line.responseMs > SLOW_MS ? "font-medium text-amber-700" : ""}
              >
                replied in {formatSeconds(line.responseMs)}
              </span>
            )}
          </Bubble>
        ))}
        {drafts.user && (
          <Bubble role="user" text={drafts.user} live>
            <span>speaking…</span>
          </Bubble>
        )}
        {drafts.aria && (
          <Bubble role="aria" text={drafts.aria} live>
            <span>speaking…</span>
          </Bubble>
        )}
      </ul>
      <div ref={end} />
    </div>
  );
}

function Bubble({
  role,
  text,
  live = false,
  children,
}: {
  role: "user" | "aria";
  text: string;
  live?: boolean;
  children: React.ReactNode;
}) {
  const mine = role === "user";
  return (
    <li className={`flex flex-col ${mine ? "items-end" : "items-start"}`}>
      <span className="mb-0.5 text-xs font-medium text-stone-500">{mine ? "You" : "Aria"}</span>
      <p
        className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2 text-[15px] leading-snug ${
          mine ? "rounded-br-sm bg-emerald-700 text-white" : "rounded-bl-sm bg-stone-100 text-stone-900"
        } ${live ? "opacity-60" : ""}`}
      >
        {text}
      </p>
      <span className="mt-0.5 flex gap-3 text-xs text-stone-500">{children}</span>
    </li>
  );
}
