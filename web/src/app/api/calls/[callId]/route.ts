import { connection } from "next/server";
import { dbFailure } from "@/lib/apiErrors";
import { isCallId } from "@/lib/callRecord";
import { getCall } from "@/lib/callsDb";
import { getSql } from "@/lib/db";

// One call in full: its record, transcript and tool calls.
export async function GET(_request: Request, ctx: RouteContext<"/api/calls/[callId]">) {
  await connection();
  const { callId } = await ctx.params;
  if (!isCallId(callId)) return Response.json({ error: "bad_call_id" }, { status: 400 });
  try {
    const call = await getCall(getSql(), callId);
    if (!call) return Response.json({ error: "not_found" }, { status: 404 });
    return Response.json(call, { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    return dbFailure("call route", error);
  }
}