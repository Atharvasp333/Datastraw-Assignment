import { connection } from "next/server";

import { NotConfigured, classifyDbError, getSql } from "@/lib/db";
import { readJsonBody } from "@/lib/readJson";
import { isSameOrigin } from "@/lib/sameOrigin";
import { parseSettings } from "@/lib/settings";
import { loadSettings, saveSettings } from "@/lib/settingsDb";
import { previewInfo } from "@/lib/voicePreview";

const noStore = { "Cache-Control": "no-store" };

function failure(error: unknown) {
  if (error instanceof NotConfigured) return Response.json({ error: "not_configured" }, { status: 500 });
  const problem = classifyDbError(error);
  console.error("settings route failed:", (error as { code?: string } | null)?.code ?? (error as Error)?.name);
  return Response.json({ error: problem }, { status: problem === "not_seeded" ? 500 : 503 });
}

// The saved settings, the voices to choose from, and whether voice previews are available.
export async function GET() {
  await connection(); // run per request, never at build time
  try {
    const { settings, voices } = await loadSettings(getSql());
    return Response.json({ settings, voices, preview: previewInfo() }, { headers: noStore });
  } catch (error) {
    return failure(error);
  }
}

// Save a complete settings object. Every value is checked here, on the server, before it is stored.
export async function PUT(request: Request) {
  if (!isSameOrigin(request)) return Response.json({ error: "forbidden" }, { status: 403 });
  const body = await readJsonBody(request);
  if (!body.ok) return Response.json({ error: body.error }, { status: body.status });
  try {
    const sql = getSql();
    const { voices } = await loadSettings(sql);
    const parsed = parseSettings(body.value, voices.map((voice) => voice.key));
    if (!parsed.ok) return Response.json({ error: "validation", errors: parsed.errors }, { status: 400 });
    return Response.json({ settings: await saveSettings(sql, parsed.value) }, { headers: noStore });
  } catch (error) {
    return failure(error);
  }
}
