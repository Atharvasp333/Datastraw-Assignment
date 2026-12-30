// Aria's control-panel settings: the allowed values and the server-side validation.
// Keep identical to agent/src/aura_agent/settings.py. agent/tests/test_settings.py reads the constants below,
// and both languages run the same cases from agent/tests/data/settings_cases.json.
// No imports from the app (no "@/" paths), so the tests can load this file on its own.

export const SPEED_MIN = 0.7;
export const SPEED_MAX = 1.3;
export const TONES = ["Friendly", "Formal", "Empathetic"] as const;
export const LANGUAGES = ["Auto", "English", "Hindi", "Hinglish"] as const;
export const REPLY_LENGTHS = ["Short", "Detailed"] as const;
export const MAX_INSTRUCTIONS_CHARS = 500;

export type Tone = (typeof TONES)[number];
export type Language = (typeof LANGUAGES)[number];
export type ReplyLength = (typeof REPLY_LENGTHS)[number];

export type Settings = {
  speed: number;
  tone: Tone;
  voice: string;
  language: Language;
  reply_length: ReplyLength;
  custom_instructions: string;
};

export type SettingsField = keyof Settings;
export const FIELDS: SettingsField[] = ["speed", "tone", "voice", "language", "reply_length", "custom_instructions"];

/**
 * Which settings reach a call that is already running. All of them do: the agent re-reads the settings every
 * couple of seconds and uses them from the next reply (the model gets new instructions, and both TTS plugins
 * copy their speed and voice for each reply). If a setting ever cannot change live, set it to false here and
 * the panel shows "Applies from next call" beside it.
 */
export const APPLIES_LIVE: Record<SettingsField, boolean> = {
  speed: true,
  tone: true,
  voice: true,
  language: true,
  reply_length: true,
  custom_instructions: true,
};

/** One plain paragraph, safe to put in the prompt. Same steps as clean_instructions() in settings.py. */
export function cleanInstructions(text: string): string {
  const kept = [...text.normalize("NFKC")]
    .filter((ch) => "\n\t ".includes(ch) || !/[\p{Cc}\p{Cf}\p{Cs}\p{Co}\p{Cn}]/u.test(ch))
    .join("");
  return kept.replaceAll("<", " ").replaceAll(">", " ").replace(/\s+/g, " ").trim();
}

export type ParseResult = { ok: true; value: Settings } | { ok: false; errors: Partial<Record<SettingsField, string>> };

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const oneOf = <T extends string>(allowed: readonly T[], value: unknown): value is T =>
  typeof value === "string" && (allowed as readonly string[]).includes(value);

/** Check a complete settings object from the browser. Never trusts the types. Reports every wrong field. */
export function parseSettings(raw: unknown, voiceKeys: readonly string[]): ParseResult {
  const errors: Partial<Record<SettingsField, string>> = {};
  const input = isRecord(raw) ? raw : {};

  let speed = 0;
  if (typeof input.speed !== "number" || !Number.isFinite(input.speed)) {
    errors.speed = "Speed must be a number.";
  } else if (input.speed < SPEED_MIN || input.speed > SPEED_MAX) {
    errors.speed = `Speed must be between ${SPEED_MIN} and ${SPEED_MAX}.`;
  } else {
    speed = Math.round(input.speed * 100) / 100;
  }

  const tone = input.tone;
  if (!oneOf(TONES, tone)) errors.tone = `Tone must be one of: ${TONES.join(", ")}.`;
  const language = input.language;
  if (!oneOf(LANGUAGES, language)) errors.language = `Language must be one of: ${LANGUAGES.join(", ")}.`;
  const replyLength = input.reply_length;
  if (!oneOf(REPLY_LENGTHS, replyLength)) errors.reply_length = `Reply length must be one of: ${REPLY_LENGTHS.join(", ")}.`;
  const voice = input.voice;
  if (typeof voice !== "string" || !voiceKeys.includes(voice)) errors.voice = "Choose one of the listed voices.";

  let instructions = "";
  const tooLong = `Custom instructions can be at most ${MAX_INSTRUCTIONS_CHARS} characters.`;
  if (typeof input.custom_instructions !== "string") {
    errors.custom_instructions = "Custom instructions must be text.";
  } else if (input.custom_instructions.length > MAX_INSTRUCTIONS_CHARS * 4) {
    errors.custom_instructions = tooLong; // refuse huge input before cleaning it
  } else {
    instructions = cleanInstructions(input.custom_instructions);
    if ([...instructions].length > MAX_INSTRUCTIONS_CHARS) errors.custom_instructions = tooLong;
  }

  if (Object.keys(errors).length > 0) return { ok: false, errors };
  return {
    ok: true,
    value: {
      speed,
      tone: tone as Tone,
      voice: voice as string,
      language: language as Language,
      reply_length: replyLength as ReplyLength,
      custom_instructions: instructions,
    },
  };
}

/** Tone hints shown in the panel. The full instructions and Hindi examples are in agent/src/aura_agent/prompt.py. */
export const TONE_HINTS: Record<Tone, { summary: string; example: string; hindiExample: string }> = {
  Friendly: {
    summary: "Warm and relaxed",
    example: "Sure thing, let me check that for you.",
    hindiExample: "नमस्ते! ज़रूर, मैं अभी देखती हूँ।",
  },
  Formal: {
    summary: "Polite and precise",
    example: "Certainly. May I have your order ID, please?",
    hindiExample: "जी, अवश्य। कृपया अपना ऑर्डर आईडी बताइए।",
  },
  Empathetic: {
    summary: "Gentle and reassuring",
    example: "I'm sorry about that. Let's sort it out together.",
    hindiExample: "इसके लिए मुझे खेद है। चलिए, इसे साथ में ठीक करते हैं।",
  },
};
