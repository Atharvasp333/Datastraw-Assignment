import { connection } from "next/server";
import { dbFailure } from "@/lib/apiErrors";
import { isRoomName } from "@/lib/callRecord";
import { findCallByRoom } from "@/lib/callsDb";
import { getSql } from "@/lib/db";

// The record of the call that was held in a room. The call screen asks for it after a call ends, and keeps
// asking for a few seconds, because the agent writes the record just after the caller leaves.
export async function GET(request: Request) {
  await connection();
  const room = new URL(request.url).searchParams.get("room");
  if (!isRoomName(room)) return Response.json({ error: "bad_room" }, { status: 400 });
  try {
    const call = await findCallByRoom(getSql(), room);
    if (!call) return Response.json({ error: "not_found" }, { status: 404 });
    return Response.json(call, { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    return dbFailure("lookup route", error);
  }
}