// The name of the agent a call asks for. Same rules and default as agent_name() in agent/src/aura_agent/config.py.
// Server only: the browser never needs it (and never sees it, because the name is inside the signed token).

export const DEFAULT_AGENT_NAME = "aria";
const PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;

type Env = Record<string, string | undefined>;

/** AGENT_NAME from the environment (default "aria"), or null if it has characters that are not allowed. */
export function resolveAgentName(env: Env = process.env): string | null {
  const raw = (env.AGENT_NAME ?? "").trim();
  if (raw === "") return DEFAULT_AGENT_NAME;
  return PATTERN.test(raw) ? raw : null;
}
