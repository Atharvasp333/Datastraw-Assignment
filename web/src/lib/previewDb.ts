import type { getSql } from "@/lib/db";
import type { Provider, VoiceIds } from "@/lib/voicePreview";

type Sql = ReturnType<typeof getSql>;

export async function findVoice(sql: Sql, key: string): Promise<VoiceIds | null> {
  const rows = await sql`SELECT cartesia_voice_id, sarvam_speaker FROM voices WHERE key = ${key}`;
  return rows.length ? { cartesia_voice_id: String(rows[0].cartesia_voice_id), sarvam_speaker: String(rows[0].sarvam_speaker) } : null;
}

export async function getCachedPreview(sql: Sql, key: string, provider: Provider, hash: string) {
  const rows = await sql`
    SELECT content_type, audio FROM voice_previews
    WHERE voice_key = ${key} AND provider = ${provider} AND text_hash = ${hash}`;
  if (rows.length === 0) return null;
  return { contentType: String(rows[0].content_type), audio: new Uint8Array(rows[0].audio as ArrayLike<number>) };
}

/** Stores a preview. If two requests raced, the first one wins and the second is ignored. */
export async function storePreview(sql: Sql, key: string, provider: Provider, hash: string, contentType: string, audio: Uint8Array) {
  const hex = `\\x${Buffer.from(audio).toString("hex")}`;
  await sql`
    INSERT INTO voice_previews (voice_key, provider, text_hash, content_type, audio)
    VALUES (${key}, ${provider}, ${hash}, ${contentType}, ${hex}::bytea)
    ON CONFLICT (voice_key, provider, text_hash) DO NOTHING`;
}
