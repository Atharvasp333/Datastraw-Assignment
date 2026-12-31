"use client";
import { useCallback, useEffect, useState } from "react";
import { type DashboardRow, type Range, rangeStart } from "./dashboard.ts";

const REFRESH_EVERY_MS = 10_000;
const REQUEST_TIMEOUT_MS = 15_000;

export type DashboardState = {
  /** "loading": nothing yet for this range. "ready": rows shown. "error": the first load failed. */
  status: "loading" | "ready" | "error";
  rows: DashboardRow[];
  /** A refresh failed but earlier rows are still shown. */
  stale: boolean;
  error: string | null;
  updatedAt: number | null;
};

const ERRORS: Record<string, string> = {
  not_seeded: "The database is missing the call records columns. Run python scripts\\seed.py once (see docs/DEPLOY.md).",
  not_configured: "DATABASE_URL is missing on this server.",
  db_unavailable: "Could not reach the database. Try again in a moment.",
};

/**
 * The dashboard's rows for one date range. It asks again every 10 seconds while the tab is visible, so the numbers
 * move as calls come in, with no reload. A failed refresh keeps the numbers already shown and says they are old.
 */
export function useDashboard(range: Range) {
  const [store, setStore] = useState<{ range: Range; state: DashboardState } | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      if (document.visibilityState === "hidden") {
        timer = setTimeout(load, REFRESH_EVERY_MS);
        return;
      }
      const since = rangeStart(range, new Date(), new Date().getTimezoneOffset());
      const url = since ? `/api/dashboard?since=${encodeURIComponent(since.toISOString())}` : "/api/dashboard";
      try {
        const response = await fetch(url, {
          cache: "no-store",
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(REQUEST_TIMEOUT_MS)]),
        });
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.error ?? "failed");
        setStore({ range, state: { status: "ready", rows: body.rows as DashboardRow[], stale: false, error: null, updatedAt: Date.now() } });
      } catch (error) {
        if (controller.signal.aborted) return;
        const message = ERRORS[error instanceof Error ? error.message : ""] ?? "Could not load the dashboard. Check your connection.";
        setStore((previous) => {
          const kept = previous && previous.range === range && previous.state.status === "ready" ? previous.state : null;
          return {
            range,
            state: kept
              ? { ...kept, stale: true, error: message }
              : { status: "error", rows: [], stale: false, error: message, updatedAt: null },
          };
        });
      }
      timer = setTimeout(load, REFRESH_EVERY_MS);
    }
    void load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [range, version]);
  const state: DashboardState =
    store?.range === range ? store.state : { status: "loading", rows: [], stale: false, error: null, updatedAt: null };
  const reload = useCallback(() => setVersion((v) => v + 1), []);
  /** Update one call's follow-up mark in the numbers on screen, without waiting for the next refresh. */
  const markFollowedUp = useCallback((callId: string, at: string | null) => {
    setStore((previous) =>
      previous
        ? {
            ...previous,
            state: {
              ...previous.state,
              rows: previous.state.rows.map((row) => (row.call_id === callId ? { ...row, followed_up_at: at } : row)),
            },
          }
        : previous,
    );
  }, []);
  return { ...state, reload, markFollowedUp };
}