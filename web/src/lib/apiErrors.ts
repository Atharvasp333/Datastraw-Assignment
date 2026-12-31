import { NotConfigured, classifyDbError } from "@/lib/db";

/** The JSON answer for a database problem. It says what to do, and never includes a connection detail. */
export function dbFailure(route: string, error: unknown): Response {
  if (error instanceof NotConfigured) return Response.json({ error: "not_configured" }, { status: 500 });
  const problem = classifyDbError(error);
  console.error(`${route} failed:`, (error as { code?: string } | null)?.code ?? (error as Error)?.name);
  return Response.json({ error: problem }, { status: problem === "not_seeded" ? 500 : 503 });
}