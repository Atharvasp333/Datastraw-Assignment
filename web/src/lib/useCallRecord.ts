"use client";
import { useEffect, useState } from "react";
import { type CallDetail, isFinal } from "./callRecord";
const POLL_EVERY_MS = 1_500;
const GIVE_UP_AFTER_MS = 25_000; // the agent saves the record a few seconds after the call, and the model labels it
const MAX_FAILURES = 4;
export type RecordLookup = {
  /** "waiting": looking for it. "ready": found, labels may still be coming. "missing": not saved. "error": could not ask. */
  state: "idle" | "waiting" | "ready" | "missing" | "error";
  detail: CallDetail | null;
};
const IDLE: RecordLookup = { state: "idle", detail: null };
/**
 * Finds the record of a finished call by its room name. The agent saves it on its own, even if this tab was
 * closed, so this only reads. It stops as soon as the record exists, or, with `untilLabelsDone`, once the
 * model's labels are in too. It gives up after about 25 seconds.
 */
export function useCallRecord(roomName: string | null, active: boolean, untilLabelsDone = false): RecordLookup {
  const [lookup, setLookup] = useState<{ room: string; value: RecordLookup } | null>(null);
  useEffect(() => {
    if (!active || !roomName) return;
    const room = roomName;
    const controller = new AbortController();
    const startedAt = Date.now();
    let failures = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const publish = (value: RecordLookup) => setLookup({ room, value });
    async function poll() {
      let latest: CallDetail | null = null;
      try {
        const response = await fetch(`/api/calls/lookup?room=${encodeURIComponent(room)}`, {
          cache: "no-store",
          signal: controller.signal,
        });
        if (response.ok) {
          latest = (await response.json()) as CallDetail;
          failures = 0;
        } else if (response.status === 404) {
          failures = 0;
        } else {
          failures += 1;
        }
      } catch {
        if (controller.signal.aborted) return;
        failures += 1;
      }
      if (latest) {
        publish({ state: "ready", detail: latest });
        if (!untilLabelsDone || isFinal(latest.analysis_status)) return;
      }
      const timedOut = Date.now() - startedAt > GIVE_UP_AFTER_MS;
      if (failures >= MAX_FAILURES) return publish({ state: "error", detail: latest });
      if (timedOut) return publish(latest ? { state: "ready", detail: latest } : { state: "missing", detail: null });
      timer = setTimeout(poll, POLL_EVERY_MS);
    }
    timer = setTimeout(poll, 800);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [roomName, active, untilLabelsDone]);
  if (!active || !roomName) return IDLE;
  return lookup?.room === roomName ? lookup.value : { state: "waiting", detail: null };
}