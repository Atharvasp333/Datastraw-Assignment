"use client";

import { useState } from "react";

import { Card } from "@/components/Card";
import { SAMPLE_ORDERS } from "@/lib/sampleOrders";

const RESET_TIMEOUT_MS = 15_000;

const RESET_ERRORS: Record<string, string> = {
  not_seeded: "The database has no demo data yet. Run python scripts/seed.py once (see docs/DEPLOY.md).",
  not_configured: "DATABASE_URL is missing on this server.",
  db_unavailable: "Could not reach the database. Try again in a moment.",
};

type Result = { ok: boolean; text: string } | null;

export function TestHelper() {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result>(null);

  async function reset() {
    setBusy(true);
    setResult(null);
    try {
      const response = await fetch("/api/reset-demo", { method: "POST", signal: AbortSignal.timeout(RESET_TIMEOUT_MS) });
      const body = await response.json().catch(() => ({}));
      if (response.ok) {
        setResult({ ok: true, text: `Demo data reset. ${body.loaded} orders are back to their starting state.` });
      } else {
        setResult({ ok: false, text: RESET_ERRORS[body.error] ?? "Reset failed. Try again." });
      }
    } catch {
      setResult({ ok: false, text: "Could not reach the server. Check your connection and try again." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Test helper">
      <p className="mb-2 text-xs text-stone-500">Demo orders. Say the order ID and the last 4 digits when Aria asks.</p>
      <table className="w-full text-left text-xs">
        <thead className="text-stone-500">
          <tr>
            <th className="pb-1 font-medium">Order</th>
            <th className="pb-1 font-medium">Last 4</th>
            <th className="pb-1 font-medium">Try</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-stone-100">
          {SAMPLE_ORDERS.map((order) => (
            <tr key={order.id} title={`${order.customer} · ${order.status}`}>
              <td className="py-1 pr-2 font-mono text-stone-900">{order.id}</td>
              <td className="py-1 pr-2 font-mono text-stone-900">{order.last4}</td>
              <td className="py-1 text-stone-600">{order.tryThis}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-3 flex items-center gap-3">
        <button
          type="button"
          onClick={reset}
          disabled={busy}
          className="rounded-lg px-3 py-1.5 text-xs font-medium text-stone-700 ring-1 ring-stone-300 transition hover:bg-stone-50 disabled:opacity-50"
        >
          {busy ? "Resetting..." : "Reset demo data"}
        </button>
        {result && (
          <p role="status" className={`text-xs ${result.ok ? "text-emerald-800" : "text-rose-700"}`}>
            {result.text}
          </p>
        )}
      </div>
    </Card>
  );
}
