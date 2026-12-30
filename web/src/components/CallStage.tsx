"use client";

import { CallTimer } from "@/components/CallTimer";
import { Orb, type OrbState } from "@/components/Orb";
import type { Drafts, Line, LevelSource, Phase, StatusLabel } from "@/lib/useCall";

type Props = {
  phase: Phase;
  status: StatusLabel;
  muted: boolean;
  lines: Line[];
  drafts: Drafts;
  startedAt: number | null;
  endedAt: number | null;
  audioBlocked: boolean;
  getLevel: (source: LevelSource) => number;
  onStart: () => void;
  onEnd: () => void;
  onToggleMute: () => void;
  onEnableAudio: () => void;
};

const CAPTION_MAX_CHARS = 170;

export function orbState(phase: Phase, status: StatusLabel): OrbState {
  if (phase === "idle") return "idle";
  if (phase === "ended") return "ended";
  if (phase === "connecting") return "connecting";
  return status === "Thinking" ? "thinking" : status === "Speaking" ? "speaking" : "listening";
}

/** The line to show under the orb: what is being said right now, or else the last thing said. */
export function captionFor(
  phase: Phase,
  status: StatusLabel,
  lines: Line[],
  drafts: Drafts,
): { who: string | null; text: string } {
  if (phase === "idle") return { who: null, text: "Press Start Call to talk to Aria." };
  if (phase === "connecting") return { who: null, text: status === "Waking Aria..." ? "Waking Aria..." : "Connecting..." };
  const last = lines.at(-1);
  const live = drafts.aria
    ? { who: "Aria", text: drafts.aria }
    : drafts.user
      ? { who: "You", text: drafts.user }
      : last
        ? { who: last.role === "aria" ? "Aria" : "You", text: last.text }
        : null;
  if (phase === "ended") return { who: null, text: "The call has ended." };
  if (!live) return { who: null, text: "Say hello to Aria." };
  // Long lines keep their end visible, because that is the part being spoken now.
  const text = live.text.length > CAPTION_MAX_CHARS ? `...${live.text.slice(-CAPTION_MAX_CHARS)}` : live.text;
  return { who: live.who, text };
}

export function CallStage(props: Props) {
  const { phase, status, muted } = props;
  const inCall = phase === "connecting" || phase === "live";
  const caption = captionFor(phase, status, props.lines, props.drafts);

  return (
    <div className="flex flex-col items-center gap-2 px-5 pb-4 pt-3">
      <Orb state={orbState(phase, status)} muted={muted} getLevel={props.getLevel} />

      <div className="flex min-h-[4.25rem] max-w-2xl flex-col items-center justify-start text-center">
        {caption.who && <span className="text-xs font-medium uppercase tracking-wide text-stone-500">{caption.who}</span>}
        <p className="text-lg leading-snug text-stone-900">{caption.text}</p>
      </div>

      <div className="flex w-full max-w-md items-center justify-between gap-4">
        <button
          type="button"
          onClick={props.onToggleMute}
          disabled={phase !== "live"}
          aria-pressed={muted}
          className={`flex w-24 items-center justify-center gap-2 rounded-full px-3 py-2 text-sm font-medium ring-1 transition disabled:cursor-not-allowed disabled:opacity-40 ${
            muted
              ? "bg-stone-800 text-white ring-stone-800 hover:bg-stone-700"
              : "text-stone-700 ring-stone-300 hover:bg-stone-50"
          }`}
        >
          <MicIcon off={muted} />
          {muted ? "Unmute" : "Mute"}
        </button>

        {inCall ? (
          <button
            type="button"
            onClick={props.onEnd}
            className="rounded-full bg-rose-600 px-7 py-2.5 text-sm font-semibold text-white transition hover:bg-rose-700"
          >
            End Call
          </button>
        ) : (
          <button
            type="button"
            onClick={props.onStart}
            className="rounded-full bg-emerald-700 px-7 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-800"
          >
            {phase === "ended" ? "Start a new call" : "Start Call"}
          </button>
        )}

        <CallTimer startedAt={props.startedAt} endedAt={props.endedAt} />
      </div>

      {muted && phase === "live" && <p className="text-xs text-stone-500">You are muted. Aria cannot hear you.</p>}
      {props.audioBlocked && (
        <button
          type="button"
          onClick={props.onEnableAudio}
          className="rounded-full px-4 py-1.5 text-sm font-medium text-amber-800 ring-1 ring-amber-300 hover:bg-amber-50"
        >
          Click to hear Aria
        </button>
      )}
    </div>
  );
}

function MicIcon({ off }: { off: boolean }) {
  return (
    <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
      {off && <path d="M4 4l16 16" />}
    </svg>
  );
}
