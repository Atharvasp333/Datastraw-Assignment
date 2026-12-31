import { connection } from "next/server";
import { dbFailure } from "@/lib/apiErrors";
import { listCalls } from "@/lib/callsDb";
import { parseReason, parseSince } from "@/lib/dashboard";
import { getSql } from "@/lib/db";

const noStore = { "Cache-Control": "no-store" };

// The list of past calls for the manager's Calls tab. Optional filters: ?since=<ISO moment>&reason=CANCEL_ORDER.
// There is no login: see docs/DEPLOY.md.
export async function GET(request: Request) {
  await connection(); // run per request, never at build time
  const params = new URL(request.url).searchParams;
  const sinceText = params.get("since");
  const reasonText = params.get("reason");
  const since = parseSince(sinceText);
  const reason = parseReason(reasonText);
  if ((sinceText && !since) || (reasonText && !reason)) return Response.json({ error: "bad_filter" }, { status: 400 });
  try {
    return Response.json({ calls: await listCalls(getSql(), { since, reason }) }, { headers: noStore });
  } catch (error) {
    return dbFailure("calls route", error);
  }
}