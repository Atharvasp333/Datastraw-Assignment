import { NotConfigured, classifyDbError, getSql } from "@/lib/db";
import { isSameOrigin } from "@/lib/sameOrigin";
import { resetSettings } from "@/lib/settingsDb";

// "Reset to default": every setting goes back to the column defaults in schema.sql.
export async function POST(request: Request) {
  if (!isSameOrigin(request)) return Response.json({ error: "forbidden" }, { status: 403 });
  try {
    return Response.json({ settings: await resetSettings(getSql()) }, { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    if (error instanceof NotConfigured) return Response.json({ error: "not_configured" }, { status: 500 });
    const problem = classifyDbError(error);
    console.error("settings reset failed:", (error as { code?: string } | null)?.code ?? (error as Error)?.name);
    return Response.json({ error: problem }, { status: problem === "not_seeded" ? 500 : 503 });
  }
}
