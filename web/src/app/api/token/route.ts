import { randomUUID } from "node:crypto";

import { RoomAgentDispatch, RoomConfiguration } from "@livekit/protocol";
import { AccessToken } from "livekit-server-sdk";

import { resolveAgentName } from "@/lib/agentName";
import { limitRequest } from "@/lib/rateLimitRoute";
import { isSameOrigin } from "@/lib/sameOrigin";

// Starts a call: makes a one-use room name, signs a short token for the caller, and puts a request
// for Aria inside the token. LiveKit dispatches Aria when the caller joins the new room.
// The API key and secret stay on the server. The browser only gets the server URL and the signed token.
export async function POST(request: Request) {
  if (!isSameOrigin(request)) {
    return Response.json({ error: "forbidden" }, { status: 403 });
  }

  const limited = await limitRequest("token", request);
  if (limited) return limited;
  const { LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET } = process.env;
  if (!LIVEKIT_URL || !LIVEKIT_API_KEY || !LIVEKIT_API_SECRET) {
    return Response.json({ error: "not_configured" }, { status: 500 });
  }

  const agentName = resolveAgentName();
  if (!agentName) return Response.json({ error: "bad_agent_name" }, { status: 500 });

  try {
    const id = randomUUID().slice(0, 8);
    const roomName = `call-${id}`;

    const token = new AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET, {
      identity: `caller-${id}`,
      ttl: "10m", // only needs to last until the browser joins
    });
    token.addGrant({ roomJoin: true, room: roomName, canPublish: true, canSubscribe: true });
    // Dispatch from the token works because every call gets a brand-new room.
    token.roomConfig = new RoomConfiguration({
      agents: [new RoomAgentDispatch({ agentName })],
    });

    return Response.json(
      { serverUrl: LIVEKIT_URL, participantToken: await token.toJwt(), roomName },
      { headers: { "Cache-Control": "no-store" } },
    );
  } catch (error) {
    console.error("token route failed:", error instanceof Error ? error.name : "unknown error");
    return Response.json({ error: "token_failed" }, { status: 500 });
  }
}
