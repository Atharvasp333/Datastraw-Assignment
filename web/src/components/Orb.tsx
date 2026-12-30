"use client";

import { useEffect, useRef } from "react";

import type { LevelSource } from "@/lib/useCall";

export type OrbState = "idle" | "connecting" | "listening" | "thinking" | "speaking" | "ended";

// Measured with a clean speech clip: the 0 to 1 volume reading peaks near 0.6, so doubling it fills the range.
const LEVEL_BOOST = 2;

/**
 * The call's centrepiece. Its colour and motion follow the state:
 * waiting (grey), connecting (amber pulse), listening (green, grows with the caller's voice),
 * thinking (blue, a spinning ring), speaking (violet, grows with Aria's voice).
 * The size follows the audio through the CSS variable --level, set directly on the element every frame,
 * so React does not re-render 60 times a second. The look itself is in globals.css (.orb).
 */
export function Orb({
  state,
  muted,
  getLevel,
}: {
  state: OrbState;
  muted: boolean;
  getLevel: (source: LevelSource) => number;
}) {
  const element = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const orb = element.current;
    if (!orb) return;
    const source: LevelSource | null = state === "listening" ? "mic" : state === "speaking" ? "agent" : null;
    if (!source) {
      orb.style.setProperty("--level", "0");
      return;
    }
    let frame = 0;
    let smooth = 0;
    const tick = () => {
      // Rises at once, falls slowly, so the orb does not flicker between words.
      smooth = Math.max(getLevel(source), smooth * 0.88);
      orb.style.setProperty("--level", Math.min(1, smooth * LEVEL_BOOST).toFixed(3));
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [state, getLevel]);

  return (
    <div ref={element} className="orb" data-state={state} data-muted={muted} aria-hidden="true">
      <span className="orb-halo" />
      <span className="orb-halo orb-halo-late" />
      <span className="orb-ring" />
      <span className="orb-core" />
    </div>
  );
}
