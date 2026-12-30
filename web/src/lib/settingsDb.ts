import type { getSql } from "@/lib/db";
import type { Settings } from "@/lib/settings";

type Sql = ReturnType<typeof getSql>;

export type VoiceInfo = { key: string; label: string; description: string };

const round2 = (value: unknown) => Math.round(Number(value) * 100) / 100;

function toSettings(row: Record<string, unknown>): Settings {
  return {
    speed: round2(row.speed), // stored as REAL, so 1.05 comes back as 1.0499999
    tone: row.tone as Settings["tone"],
    voice: String(row.voice),
    language: row.language as Settings["language"],
    reply_length: row.reply_length as Settings["reply_length"],
    custom_instructions: String(row.custom_instructions ?? ""),
  };
}

const toVoices = (rows: Record<string, unknown>[]): VoiceInfo[] =>
  rows.map((row) => ({ key: String(row.key), label: String(row.label), description: String(row.description) }));

/** The saved settings and the voices the panel offers, in one round trip. */
export async function loadSettings(sql: Sql): Promise<{ settings: Settings; voices: VoiceInfo[] }> {
  const [settingsRows, voiceRows] = await sql.transaction([
    sql`SELECT speed, tone, voice, language, reply_length, custom_instructions FROM settings WHERE id = 1`,
    sql`SELECT key, label, description FROM voices ORDER BY sort_order`,
  ]);
  if (settingsRows.length === 0) throw Object.assign(new Error("settings row missing"), { code: "42P01" });
  return { settings: toSettings(settingsRows[0]), voices: toVoices(voiceRows) };
}

/** Saves already-validated settings. The database repeats the checks (CHECK constraints). */
export async function saveSettings(sql: Sql, s: Settings): Promise<Settings> {
  const rows = await sql`
    INSERT INTO settings (id, speed, tone, voice, language, reply_length, custom_instructions, updated_at)
    VALUES (1, ${s.speed}, ${s.tone}, ${s.voice}, ${s.language}, ${s.reply_length}, ${s.custom_instructions}, now())
    ON CONFLICT (id) DO UPDATE SET
      speed = EXCLUDED.speed, tone = EXCLUDED.tone, voice = EXCLUDED.voice, language = EXCLUDED.language,
      reply_length = EXCLUDED.reply_length, custom_instructions = EXCLUDED.custom_instructions, updated_at = now()
    RETURNING speed, tone, voice, language, reply_length, custom_instructions`;
  return toSettings(rows[0]);
}

/** Puts every setting back to its default, using the SQL function reset_settings() in schema.sql. */
export async function resetSettings(sql: Sql): Promise<Settings> {
  const [, rows] = await sql.transaction([
    sql`SELECT reset_settings()`,
    sql`SELECT speed, tone, voice, language, reply_length, custom_instructions FROM settings WHERE id = 1`,
  ]);
  return toSettings(rows[0]);
}
