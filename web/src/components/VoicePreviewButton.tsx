"use client";

import { useEffect, useRef, useState } from "react";
import { BTN_SECONDARY } from "@/components/AdminUi";

type State = "idle" | "loading" | "playing" | "error";

/** An error whose text is safe and useful to show. Anything else (a browser error) gets a general message. */
class PreviewProblem extends Error {}

const ERRORS: Record<string, string> = {
  previews_unavailable: "Previews need TTS_PROVIDER and that provider's API key on this server.",
  preview_failed: "The speech provider could not make the sample. Try again in a minute.",
  unknown_voice: "That voice is not in the list any more.",
  rate_limited: "Too many previews from this network. Wait a few minutes and try again.",
  not_seeded: "Run python scripts\\seed.py once so the voices exist.",
  db_unavailable: "Could not reach the database. Try again in a moment.",
};

// Only one sample plays at a time, across both buttons.
let stopOther: (() => void) | null = null;

/** Plays the cached sample for one voice. The first play anywhere makes it (a few seconds); every later play is instant. */
export function VoicePreviewButton({ voiceKey, version, available }: { voiceKey: string; version: string; available: boolean }) {
  const [state, setState] = useState<State>("idle");
  const [error, setError] = useState<string | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const objectUrl = useRef<string | null>(null);

  function stop() {
    audio.current?.pause();
    audio.current = null;
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
    objectUrl.current = null;
    setState("idle");
  }

  // Leaving the panel stops the sound and frees the audio.
  useEffect(
    () => () => {
      audio.current?.pause();
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
    },
    [],
  );

  async function play() {
    if (state === "playing") return stop();
    if (state === "loading") return;
    stopOther?.();
    setError(null);
    setState("loading");
    try {
      const response = await fetch(`/api/voice-preview?voice=${encodeURIComponent(voiceKey)}&v=${encodeURIComponent(version)}`, {
        signal: AbortSignal.timeout(30_000),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new PreviewProblem(ERRORS[body.error] ?? "The preview could not be played.");
      }
      const url = URL.createObjectURL(await response.blob());
      objectUrl.current = url;
      const element = new Audio(url);
      audio.current = element;
      element.onended = stop;
      element.onerror = () => {
        stop();
        setError("The browser could not play that sample.");
        setState("error");
      };
      stopOther = stop;
      await element.play();
      setState("playing");
    } catch (caught) {
      stop();
      setError(
        caught instanceof PreviewProblem
          ? caught.message
          : caught instanceof Error && caught.name === "TimeoutError"
            ? "The preview took too long. Try again."
            : "The browser could not play that sample.",
      );
      setState("error");
    }
  }

  return (
    <div className="flex flex-col items-end">
      <button
        type="button"
        onClick={play}
        disabled={!available}
        title={available ? undefined : ERRORS.previews_unavailable}
        className={BTN_SECONDARY}
      >
        {state === "loading" ? (
          "Preparing..."
        ) : state === "playing" ? (
          <>
            <svg viewBox="0 0 24 24" className="size-3.5 text-emerald-700" fill="currentColor" aria-hidden="true">
              <rect x="6" y="6" width="12" height="12" rx="2" />
            </svg>
            Stop
          </>
        ) : (
          <>
            <svg viewBox="0 0 24 24" className="size-3.5 text-stone-600" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <polygon points="6 4 20 12 6 20 6 4" />
            </svg>
            Preview
          </>
        )}
      </button>
      {error && (
        <p role="alert" className="mt-1 max-w-52 text-right text-xs text-rose-800">
          {error}
        </p>
      )}
    </div>
  );
}
