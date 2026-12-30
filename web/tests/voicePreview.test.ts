// Voice preview requests and parsing. Every test uses a fake fetch: nothing here calls Cartesia or Sarvam.
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  CARTESIA_MODEL,
  PREVIEW_TEXT,
  PreviewError,
  SARVAM_MODEL,
  activeProvider,
  buildPreviewRequest,
  generatePreview,
  previewInfo,
  textHash,
} from "../src/lib/voicePreview.ts";

const voice = { cartesia_voice_id: "11111111-2222-3333-4444-555555555555", sarvam_speaker: "ishita_enhi_customer" };
const SECRET = "sk_test_SECRET_VALUE";

test("the sample has English and Hindi in it", () => {
  assert.match(PREVIEW_TEXT, /Aria from Aura Skincare/);
  assert.match(PREVIEW_TEXT, /[\u0900-\u097F]/u);
});

test("the Cartesia request follows the REST docs", () => {
  const { url, init } = buildPreviewRequest("cartesia", voice, SECRET);
  assert.equal(url, "https://api.cartesia.ai/tts/bytes");
  assert.equal(init.method, "POST");
  assert.equal(init.headers.Authorization, `Bearer ${SECRET}`);
  assert.equal(init.headers["Cartesia-Version"], "2026-08-14");
  const body = JSON.parse(init.body);
  assert.deepEqual(body, {
    model_id: CARTESIA_MODEL,
    transcript: PREVIEW_TEXT,
    voice: voice.cartesia_voice_id,
    language: "hi",
    output_format: { container: "mp3", sample_rate: 44100, bit_rate: 128000 },
  });
});

test("the Sarvam request follows the REST docs", () => {
  const { url, init } = buildPreviewRequest("sarvam", voice, SECRET);
  assert.equal(url, "https://api.sarvam.ai/text-to-speech");
  assert.equal(init.headers["api-subscription-key"], SECRET);
  assert.deepEqual(JSON.parse(init.body), {
    text: PREVIEW_TEXT,
    language_code: "hi-IN",
    speaker: voice.sarvam_speaker,
    model: SARVAM_MODEL,
    output_audio_codec: "mp3",
  });
});

test("the key is only ever in the header, never in the body or the URL", () => {
  for (const provider of ["cartesia", "sarvam"] as const) {
    const { url, init } = buildPreviewRequest(provider, voice, SECRET);
    assert.ok(!url.includes(SECRET) && !init.body.includes(SECRET));
  }
});

const fakeFetch = (respond: () => Response | Promise<Response>) => {
  const calls: { url: string; init: RequestInit }[] = [];
  const impl = (async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    return respond();
  }) as unknown as typeof fetch;
  return { impl, calls };
};

test("Cartesia audio bytes come back as they are", async () => {
  const bytes = new Uint8Array([1, 2, 3, 4]);
  const { impl, calls } = fakeFetch(() => new Response(bytes));
  const result = await generatePreview("cartesia", voice, SECRET, impl);
  assert.deepEqual([...result.audio], [1, 2, 3, 4]);
  assert.equal(result.contentType, "audio/mpeg");
  assert.equal(calls.length, 1);
});

test("Sarvam audio is decoded from base64", async () => {
  const { impl } = fakeFetch(() => Response.json({ request_id: "x", audios: [Buffer.from([9, 8, 7]).toString("base64")] }));
  const result = await generatePreview("sarvam", voice, SECRET, impl);
  assert.deepEqual([...result.audio], [9, 8, 7]);
});

test("a provider error becomes a PreviewError with the status and no key or body", async () => {
  const { impl } = fakeFetch(() => new Response(`{"error":"bad key ${SECRET}"}`, { status: 401 }));
  await assert.rejects(generatePreview("cartesia", voice, SECRET, impl), (error: unknown) => {
    assert.ok(error instanceof PreviewError);
    assert.equal(error.status, 401);
    assert.ok(!error.message.includes(SECRET));
    return true;
  });
});

test("a network failure becomes a PreviewError", async () => {
  const impl = (async () => {
    throw new TypeError("fetch failed");
  }) as unknown as typeof fetch;
  await assert.rejects(generatePreview("sarvam", voice, SECRET, impl), PreviewError);
});

test("Sarvam with no audio in the answer is an error, not silence", async () => {
  for (const body of [{ audios: [] }, { audios: [""] }, {}, { audios: [5] }]) {
    const { impl } = fakeFetch(() => Response.json(body));
    await assert.rejects(generatePreview("sarvam", voice, SECRET, impl), PreviewError);
  }
});

test("previews are available only for the provider in use and only with its key", () => {
  assert.equal(activeProvider({ TTS_PROVIDER: "cartesia", CARTESIA_API_KEY: "k" }), "cartesia");
  assert.equal(activeProvider({ TTS_PROVIDER: "Sarvam", SARVAM_API_KEY: "k" }), "sarvam");
  assert.equal(activeProvider({ TTS_PROVIDER: "cartesia", SARVAM_API_KEY: "k" }), null);
  assert.equal(activeProvider({ TTS_PROVIDER: "cartesia" }), null);
  assert.equal(activeProvider({ CARTESIA_API_KEY: "k" }), null);
  assert.equal(activeProvider({ TTS_PROVIDER: "other", CARTESIA_API_KEY: "k", SARVAM_API_KEY: "k" }), null);
});

test("the preview version changes with the provider and the text, and never holds a key", () => {
  const a = previewInfo({ TTS_PROVIDER: "cartesia", CARTESIA_API_KEY: SECRET });
  const b = previewInfo({ TTS_PROVIDER: "sarvam", SARVAM_API_KEY: SECRET });
  assert.equal(a.available, true);
  assert.notEqual(a.version, b.version);
  assert.ok(!a.version.includes(SECRET));
  assert.deepEqual(previewInfo({}), { available: false, provider: null, version: "" });
  assert.notEqual(textHash("one"), textHash("two"));
  assert.equal(textHash(), textHash(PREVIEW_TEXT));
});
