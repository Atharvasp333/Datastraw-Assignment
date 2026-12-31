import { connection } from "next/server";

import { NotConfigured, classifyDbError, getSql } from "@/lib/db";
import { findVoice, getCachedPreview, storePreview } from "@/lib/previewDb";
import { limitRequest } from "@/lib/rateLimitRoute";
import { PREVIEW_TEXT, PreviewError, activeProvider, generatePreview, textHash, type PreviewAudio } from "@/lib/voicePreview";

// One sample per voice and provider. The first request makes it (one call to the speech provider) and stores
// it in the database. Every later request, from any visitor, is served from there with no provider call.

const inflight = new Map<string, Promise<PreviewAudio>>(); // two clicks at once make one provider call
const failedAt = new Map<string, number>(); // after a failure, do not hammer the provider for a minute
const RETRY_AFTER_MS = 60_000;

const audioResponse = ({ contentType, audio }: PreviewAudio) =>
  new Response(new Uint8Array(audio), {
    headers: {
      "Content-Type": contentType,
      // The page asks with ?v=<provider>-<text hash>, so this exact URL can never change its audio.
      "Cache-Control": "public, max-age=31536000, immutable",
    },
  });

export async function GET(request: Request) {
  await connection(); // per request, never at build time
  const limited = await limitRequest("preview", request);
  if (limited) return limited;
  const key = new URL(request.url).searchParams.get("voice") ?? "";
  const provider = activeProvider();
  if (!provider) return Response.json({ error: "previews_unavailable" }, { status: 503 });

  try {
    const sql = getSql();
    const voice = await findVoice(sql, key);
    if (!voice) return Response.json({ error: "unknown_voice" }, { status: 404 });

    const hash = textHash(PREVIEW_TEXT);
    const cached = await getCachedPreview(sql, key, provider, hash);
    if (cached) return audioResponse(cached);

    const id = `${provider}:${key}:${hash}`;
    if (Date.now() - (failedAt.get(id) ?? 0) < RETRY_AFTER_MS) {
      return Response.json({ error: "preview_failed" }, { status: 502 });
    }
    let pending = inflight.get(id);
    if (!pending) {
      const apiKey = (provider === "cartesia" ? process.env.CARTESIA_API_KEY : process.env.SARVAM_API_KEY) ?? "";
      pending = generatePreview(provider, voice, apiKey).finally(() => inflight.delete(id));
      inflight.set(id, pending);
    }
    const made = await pending;
    await storePreview(sql, key, provider, hash, made.contentType, made.audio);
    return audioResponse(made);
  } catch (error) {
    if (error instanceof NotConfigured) return Response.json({ error: "not_configured" }, { status: 500 });
    if (error instanceof PreviewError) {
      failedAt.set(`${provider}:${key}:${textHash(PREVIEW_TEXT)}`, Date.now());
      console.error("voice preview failed:", error.message);
      return Response.json({ error: "preview_failed" }, { status: 502 });
    }
    const problem = classifyDbError(error);
    console.error("voice preview failed:", (error as { code?: string } | null)?.code ?? (error as Error)?.name);
    return Response.json({ error: problem }, { status: problem === "not_seeded" ? 500 : 503 });
  }
}
