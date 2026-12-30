export type BodyResult = { ok: true; value: unknown } | { ok: false; status: number; error: string };

/** Reads a small JSON body. Refuses anything big before parsing it. */
export async function readJsonBody(request: Request, maxBytes = 8_192): Promise<BodyResult> {
  const declared = Number(request.headers.get("content-length") ?? 0);
  if (declared > maxBytes) return { ok: false, status: 413, error: "payload_too_large" };
  const text = await request.text();
  if (text.length > maxBytes) return { ok: false, status: 413, error: "payload_too_large" };
  try {
    return { ok: true, value: JSON.parse(text) };
  } catch {
    return { ok: false, status: 400, error: "bad_json" };
  }
}
