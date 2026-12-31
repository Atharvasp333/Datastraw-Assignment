// Every message the caller can see when something goes wrong. Each says what happened and what to do next.

export type Notice = { kind: "error" | "info"; title: string; detail: string };

export const NOTICES = {
  waking: {
    kind: "info",
    title: "Waking Aria...",
    detail: "Aria was asleep and is starting up. This can take up to 20 seconds.",
  },
  reconnecting: {
    kind: "info",
    title: "Connection lost",
    detail: "Trying to reconnect. If it does not come back, the call will end.",
  },
  silence: {
    kind: "info",
    title: "Aria ended the call",
    detail: "She did not hear anything for a while, so she said goodbye. Press Start Call to talk again.",
  },
  agentTimeout: {
    kind: "error",
    title: "Aria did not join",
    detail: "Aria did not join the call within 30 seconds. Please wait a moment and press Start Call again.",
  },
  dropped: {
    kind: "error",
    title: "Call dropped",
    detail: "The connection was lost. Check your internet and press Start Call to try again.",
  },
  connectFailed: {
    kind: "error",
    title: "Could not connect",
    detail: "The call could not be set up. Check your internet connection and try again.",
  },
  tokenFailed: {
    kind: "error",
    title: "Could not start the call",
    detail: "The server could not set up a call. Please try again in a moment.",
  },
  rateLimited: {
    kind: "error",
    title: "Too many calls started",
    detail: "Calls from this network were started too often in a short time. Wait a few minutes, then press Start Call again.",
  },
  notConfigured: {
    kind: "error",
    title: "Calls are not set up on this server",
    detail: "LIVEKIT_URL, LIVEKIT_API_KEY or LIVEKIT_API_SECRET is missing. See docs/DEPLOY.md.",
  },
} satisfies Record<string, Notice>;

/** The microphone problem, from the error the browser gives for a failed getUserMedia. */
export function micNotice(error: unknown): Notice {
  const name = error instanceof Error ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") {
    return {
      kind: "error",
      title: "Microphone is blocked",
      detail:
        "Aria needs your microphone. Click the lock icon next to the address bar, set Microphone to Allow, then press Start Call again.",
    };
  }
  if (name === "NotFoundError") {
    return {
      kind: "error",
      title: "No microphone found",
      detail: "Plug in or turn on a microphone, then press Start Call again. Calls also need https or localhost.",
    };
  }
  if (name === "NotReadableError") {
    return {
      kind: "error",
      title: "Microphone is in use",
      detail: "Another app may be using your microphone. Close it and press Start Call again.",
    };
  }
  return {
    kind: "error",
    title: "Could not open the microphone",
    detail: "Check your microphone and browser settings, then press Start Call again.",
  };
}

const PROVIDER_NAMES = {
  stt: "speech recognition",
  llm: "language model",
  tts: "voice",
} as const;

/** A provider Aria depends on failed for good, so she ended the call. */
export function providerNotice(provider: keyof typeof PROVIDER_NAMES | null): Notice {
  // Aria has a backup for the language model and the voice, so for those two both have failed by now.
  const what =
    provider === "llm" || provider === "tts"
      ? `Aria's ${PROVIDER_NAMES[provider]} service and its backup`
      : provider
        ? `Aria's ${PROVIDER_NAMES[provider]} service`
        : "One of Aria's services";
  return {
    kind: "error",
    title: "Aria had a problem",
    detail: `${what} stopped working, so the call ended. Please press Start Call to try again in a minute.`,
  };
}
