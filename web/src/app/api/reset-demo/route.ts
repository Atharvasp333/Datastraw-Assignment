import { neon } from "@neondatabase/serverless";

import { isSameOrigin } from "@/lib/sameOrigin";

// "Reset demo data": puts the six demo orders back as they were.
// The orders are defined once, in the SQL function reset_demo_orders() (agent/src/aura_agent/schema.sql).
// agent/scripts/seed.py calls the same function, so this route holds no copy of the data.
export async function POST(request: Request) {
  if (!isSameOrigin(request)) {
    return Response.json({ error: "forbidden" }, { status: 403 });
  }

  const databaseUrl = process.env.DATABASE_URL;
  if (!databaseUrl) {
    return Response.json({ error: "not_configured" }, { status: 500 });
  }

  try {
    const sql = neon(databaseUrl);
    const rows = await sql`SELECT reset_demo_orders() AS loaded`;
    return Response.json({ loaded: Number(rows[0]?.loaded ?? 0) }, { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    // 42883 = the function does not exist yet, so the database was never seeded.
    const code = (error as { code?: string } | null)?.code;
    console.error("reset-demo failed:", code ?? (error instanceof Error ? error.name : "unknown error"));
    return Response.json({ error: code === "42883" ? "not_seeded" : "db_unavailable" }, { status: 500 });
  }
}
