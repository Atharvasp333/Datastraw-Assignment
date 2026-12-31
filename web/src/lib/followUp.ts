/** Mark a call as followed up (done = true) or clear the mark. Returns the new time (ISO), null if cleared, or throws. */
export async function setFollowUp(callId: string, done: boolean): Promise<string | null> {
  const response = await fetch(`/api/calls/${callId}/follow-up`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ done }),
    signal: AbortSignal.timeout(10_000),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error ?? "failed");
  return (body.followed_up_at as string | null) ?? null;
}