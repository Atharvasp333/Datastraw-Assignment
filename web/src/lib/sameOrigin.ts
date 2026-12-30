/**
 * True when a browser request comes from this site itself (or has no Origin header, as with curl).
 * It stops other websites from using our call and reset endpoints from a visitor's browser.
 * It is not a login: anyone can still call the endpoint directly.
 */
export function isSameOrigin(request: Request): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return true;
  try {
    return new URL(origin).host === request.headers.get("host");
  } catch {
    return false;
  }
}
