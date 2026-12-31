import { connection } from "next/server";
import { NotConfigured, classifyDbError, getSql } from "@/lib/db";
import { listCalls } from "@/lib/callsDb";
const noStore = { "Cache-Control": "no-store" };
export function callsFailure(error: unknown) {
  if (error instanceof NotConfigured) return Response.json({ error: "not_configured" }, { status: 500 });
  const problem = classifyDbError(error);
  console.error("calls route failed:", (error as { code?: string } | null)?.code ?? (error as Error)?.name);
  return Response.json({ error: problem }, { status: problem === "not_seeded" ? 500 : 503 });
}
// The list of past calls for /admin. There is no login: see docs/DEPLOY.md.
export async function GET() {
  await connection(); // run per request, never at build time
  try {
    return Response.json({ calls: await listCalls(getSql()) }, { headers: noStore });
  } catch (error) {
    return callsFailure(error);
  }
}