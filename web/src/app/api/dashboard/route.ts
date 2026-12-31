import { connection } from "next/server";
import { dbFailure } from "@/lib/apiErrors";
import { dashboardRows } from "@/lib/callsDb";
import { parseSince } from "@/lib/dashboard";
import { getSql } from "@/lib/db";

// The saved calls the manager dashboard is built from (?since=<ISO moment> limits them). The browser works out
// the numbers from these rows, so there is one place for each calculation: lib/dashboard.ts.
export async function GET(request: Request) {
  await connection();
  const sinceText = new URL(request.url).searchParams.get("since");
  const since = parseSince(sinceText);
  if (sinceText && !since) return Response.json({ error: "bad_filter" }, { status: 400 });
  try {
    const rows = await dashboardRows(getSql(), since);
    return Response.json({ rows, generated_at: new Date().toISOString() }, { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    return dbFailure("dashboard route", error);
  }
}