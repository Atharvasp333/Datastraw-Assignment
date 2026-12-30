"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { Settings, SettingsField } from "./settings";
import type { VoiceInfo } from "./settingsDb";

export type PreviewInfo = { available: boolean; provider: string | null; version: string };
type Loaded = { settings: Settings; voices: VoiceInfo[]; preview: PreviewInfo };
export type SaveState = "idle" | "saving" | "saved" | "error";
export type FieldErrors = Partial<Record<SettingsField, string>>;

const REQUEST_TIMEOUT_MS = 10_000;
const TYPING_DELAY_MS = 600; // wait for the manager to stop typing or dragging before saving

const ERROR_TEXT: Record<string, string> = {
  not_seeded: "The database has no settings table yet. Run python scripts\\seed.py once (see docs/DEPLOY.md).",
  not_configured: "DATABASE_URL is missing on this server.",
  db_unavailable: "Could not reach the database. Try again in a moment.",
  forbidden: "This request was refused.",
  payload_too_large: "That is too much text.",
};

async function request(url: string, init?: RequestInit) {
  const response = await fetch(url, { ...init, signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) });
  const body = await response.json().catch(() => ({}));
  return { ok: response.ok, status: response.status, body };
}

const messageFor = (body: { error?: string }) => ERROR_TEXT[body.error ?? ""] ?? "Something went wrong. Try again.";

/**
 * Loads the saved settings and saves every change as it is made. There is no Save button: a choice is saved
 * at once, and typing or dragging a slider is saved when it pauses. Only one save runs at a time, and a save
 * always sends the newest values, so quick changes never overwrite each other out of order.
 */
export function useSettings() {
  const [data, setData] = useState<Loaded | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});

  const latest = useRef<Settings | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const saving = useRef(false);
  const again = useRef(false);
  const alive = useRef(true);

  // Reads the saved settings. Sets no state itself, so the effect below can call it.
  const fetchSaved = useCallback(async (): Promise<{ loaded: Loaded } | { error: string }> => {
    try {
      const { ok, body } = await request("/api/settings");
      if (!ok) return { error: messageFor(body) };
      return { loaded: { settings: body.settings, voices: body.voices, preview: body.preview } };
    } catch {
      return { error: "Could not reach the server. Check your connection." };
    }
  }, []);

  const show = useCallback((result: { loaded: Loaded } | { error: string }) => {
    if (!alive.current) return;
    if ("error" in result) {
      setLoadError(result.error);
      return;
    }
    latest.current = result.loaded.settings;
    setData(result.loaded);
    setLoadError(null);
  }, []);

  const load = useCallback(() => fetchSaved().then(show), [fetchSaved, show]);

  useEffect(() => {
    alive.current = true;
    void fetchSaved().then(show);
    return () => {
      alive.current = false;
      clearTimeout(timer.current);
    };
  }, [fetchSaved, show]);

  const save = useCallback(async () => {
    if (saving.current) {
      again.current = true; // the running save will send the newest values when it ends
      return;
    }
    saving.current = true;
    setSaveState("saving");
    try {
      do {
        again.current = false;
        const { ok, status, body } = await request("/api/settings", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(latest.current),
        });
        if (!alive.current) return;
        if (!ok) {
          if (status === 400 && body.errors) {
            setFieldErrors(body.errors);
            setSaveMessage("Some values were not accepted.");
            void load(); // show what is really saved
          } else {
            setSaveMessage(messageFor(body));
          }
          setSaveState("error");
          return;
        }
        setFieldErrors({});
        setSaveMessage(null);
      } while (again.current);
      setSaveState("saved");
    } catch {
      if (alive.current) {
        setSaveMessage("Could not reach the server. Your change is not saved yet.");
        setSaveState("error");
      }
    } finally {
      saving.current = false;
    }
  }, [load]);

  /** Change one or more settings. `wait` is true for typing and sliders, false for a button press. */
  const change = useCallback(
    (patch: Partial<Settings>, wait = false) => {
      if (!latest.current) return;
      latest.current = { ...latest.current, ...patch };
      setData((previous) => (previous ? { ...previous, settings: latest.current as Settings } : previous));
      setFieldErrors((previous) => {
        const next = { ...previous };
        for (const key of Object.keys(patch) as SettingsField[]) delete next[key];
        return next;
      });
      setSaveState("saving");
      clearTimeout(timer.current);
      timer.current = setTimeout(() => void save(), wait ? TYPING_DELAY_MS : 0);
    },
    [save],
  );

  const retry = useCallback(() => void save(), [save]);

  const reset = useCallback(async () => {
    clearTimeout(timer.current);
    setSaveState("saving");
    try {
      const { ok, body } = await request("/api/settings/reset", { method: "POST" });
      if (!alive.current) return;
      if (!ok) {
        setSaveMessage(messageFor(body));
        setSaveState("error");
        return;
      }
      latest.current = body.settings;
      setData((previous) => (previous ? { ...previous, settings: body.settings } : previous));
      setFieldErrors({});
      setSaveMessage(null);
      setSaveState("saved");
    } catch {
      if (alive.current) {
        setSaveMessage("Could not reach the server. Nothing was reset.");
        setSaveState("error");
      }
    }
  }, []);

  return { data, loadError, saveState, saveMessage, fieldErrors, change, retry, reset, reload: load };
}
