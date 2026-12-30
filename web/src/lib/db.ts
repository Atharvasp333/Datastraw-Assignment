import { neon } from "@neondatabase/serverless";

export class NotConfigured extends Error {}

/** A Neon HTTP query function, or NotConfigured if there is no DATABASE_URL. The URL never leaves the server. */
export function getSql() {
  const url = process.env.DATABASE_URL;
  if (!url) throw new NotConfigured("DATABASE_URL is not set");
  return neon(url);
}

export type DbProblem = "not_seeded" | "db_unavailable";

/**
 * Turns a database error into something safe to tell the browser.
 * 42P01 = a table is missing and 42883 = a function is missing, so schema.sql has not been applied yet.
 */
export function classifyDbError(error: unknown): DbProblem {
  const code = (error as { code?: string } | null)?.code;
  return code === "42P01" || code === "42883" || code === "42703" ? "not_seeded" : "db_unavailable";
}
