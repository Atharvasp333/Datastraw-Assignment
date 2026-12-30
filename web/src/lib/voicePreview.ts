import { createHash } from "node:crypto";

// Voice previews: one short sample per voice, made once on the server and cached in the database.
// The model, language and API details below follow the providers' REST docs and must match the agent
// (agent/src/aura_agent/providers.py); agent/tests/test_settings.py checks the model names.

export const CARTESIA_MODEL = "sonic-3.6";
export const CARTESIA_LANGUAGE = "hi";
export const CARTESIA_API_VERSION = "2026-08-14";
export const SARVAM_MODEL = "bulbul:v4-flash";
export const SARVAM_LANGUAGE = "hi-IN";

// English and Hindi in one sample, because that is what both voices are chosen for.
export const PREVIEW_TEXT =
  "Hello, I'm Aria from Aura Skincare. How can I help you today? नमस्ते, मैं आपकी मदद के लिए यहाँ हूँ।";

export type Provider = "cartesia" | "sarvam";
export type VoiceIds = { cartesia_voice_id: string; sarvam_speaker: string };
type Env = Record<string, string | undefined>;

export const textHash = (text: string = PREVIEW_TEXT) => createHash("sha256").update(text).digest("hex").slice(0, 16);

/** Which provider the agent speaks with (TTS_PROVIDER), if this server also has that provider's API key. */
export function activeProvider(env: Env = process.env): Provider | null {
  const provider = (env.TTS_PROVIDER ?? "").trim().toLowerCase();
  if (provider === "cartesia" && env.CARTESIA_API_KEY) return "cartesia";
  if (provider === "sarvam" && env.SARVAM_API_KEY) return "sarvam";
  return null;
}

/** What the panel needs to know. `version` goes in the audio URL so a changed provider or text is never served from a stale browser cache. */
export function previewInfo(env: Env = process.env) {
  const provider = activeProvider(env);
  return { available: provider !== null, provider, version: provider ? `${provider}-${textHash()}` : "" };
}

export class PreviewError extends Error {
  readonly status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.status = status;
  }
}

/** The exact request for one provider. Pure, so a test can check it without calling anything. */
export type PreviewRequest = { url: string; init: { method: string; headers: Record<string, string>; body: string } };

export function buildPreviewRequest(provider: Provider, voice: VoiceIds, apiKey: string, text: string = PREVIEW_TEXT): PreviewRequest {
  if (provider === "cartesia") {
    return {
      url: "https://api.cartesia.ai/tts/bytes",
      init: {
        method: "POST",
        headers: {
          Authorization: `Bearer ${apiKey}`,
          "Cartesia-Version": CARTESIA_API_VERSION,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          model_id: CARTESIA_MODEL,
          transcript: text,
          voice: voice.cartesia_voice_id,
          language: CARTESIA_LANGUAGE,
          output_format: { container: "mp3", sample_rate: 44100, bit_rate: 128000 },
        }),
      },
    };
  }
  return {
    url: "https://api.sarvam.ai/text-to-speech",
    init: {
      method: "POST",
      headers: { "api-subscription-key": apiKey, "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        language_code: SARVAM_LANGUAGE,
        speaker: voice.sarvam_speaker,
        model: SARVAM_MODEL,
        output_audio_codec: "mp3",
      }),
    },
  };
}

export type PreviewAudio = { contentType: string; audio: Uint8Array };

/** Calls the provider once. Throws PreviewError with the HTTP status only, never the key or the response body. */
export async function generatePreview(
  provider: Provider,
  voice: VoiceIds,
  apiKey: string,
  fetchImpl: typeof fetch = fetch,
): Promise<PreviewAudio> {
  const { url, init } = buildPreviewRequest(provider, voice, apiKey);
  let response: Response;
  try {
    response = await fetchImpl(url, { ...init, signal: AbortSignal.timeout(20_000) });
  } catch {
    throw new PreviewError("The speech provider did not answer.");
  }
  if (!response.ok) throw new PreviewError(`The speech provider returned ${response.status}.`, response.status);

  if (provider === "cartesia") {
    return { contentType: "audio/mpeg", audio: new Uint8Array(await response.arrayBuffer()) };
  }
  const body = (await response.json().catch(() => null)) as { audios?: unknown } | null;
  const first = Array.isArray(body?.audios) ? body.audios[0] : undefined;
  if (typeof first !== "string" || first.length === 0) throw new PreviewError("The speech provider sent no audio.");
  return { contentType: "audio/mpeg", audio: new Uint8Array(Buffer.from(first, "base64")) };
}
