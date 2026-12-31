import { connection } from "next/server";
import { dbFailure } from "@/lib/apiErrors";
import { isCallId } from "@/lib/callRecord";
import { setFollowedUp } from "@/lib/callsDb";
import { getSql } from "@/lib/db";
import { readJsonBody } from "@/lib/readJson";
import { isSameOrigin } from "@/lib/sameOrigin";

// The manager marks a call as followed up ({"done": true}), or clears the mark ({"done": false}).
export async function POST(request: Request, ctx: RouteContext<"/api/calls/[callId]/follow-up">) {
  await connection();
  if (!isSameOrigin(request)) return Response.json({ error: "forbidden" }, { status: 403 });
  const { callId } = await ctx.params;
  if (!isCallId(callId)) return Response.json({ error: "bad_call_id" }, { status: 400 });
  const body = await readJsonBody(request, 200);
  if (!body.ok) return Response.json({ error: body.error }, { status: body.status });
  const done = (body.value as { done?: unknown } | null)?.done;
  if (typeof done !== "boolean") return Response.json({ error: "bad_body" }, { status: 400 });
  try {
    const at = await setFollowedUp(getSql(), callId, done);
    if (at === undefined) return Response.json({ error: "not_found" }, { status: 404 });
    return Response.json({ followed_up_at: at }, { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    return dbFailure("follow-up route", error);
  }
}