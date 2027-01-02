"use client";

import { useState } from "react";
import { BTN_SECONDARY, CARD_SURFACE, FOCUS_RING, FOCUS_RING_INSET } from "@/components/AdminUi";
import { VoicePreviewButton } from "@/components/VoicePreviewButton";
import {
  APPLIES_LIVE,
  LANGUAGES,
  MAX_INSTRUCTIONS_CHARS,
  REPLY_LENGTHS,
  SPEED_MAX,
  SPEED_MIN,
  TONES,
  TONE_HINTS,
  type SettingsField,
} from "@/lib/settings";
import { useSettings, type SaveState } from "@/lib/useSettings";

/** Strip vendor and model voice names (e.g. "Sana on Cartesia, Ishita on Sarvam.") from voice descriptions. */
function cleanVoiceDescription(description: string): string {
  return description
    .split(/(?<=[.!?])\s+/)
    .filter((part) => !/\b(cartesia|sarvam)\b/i.test(part))
    .join(" ")
    .trim();
}

function SaveStatus({ state, onRetry }: { state: SaveState; onRetry: () => void }) {
  return (
    <div role="status" aria-live="polite" className="min-h-7 flex items-center">
      {state === "saving" && <span className="text-xs font-medium text-stone-600">Saving...</span>}
      {state === "saved" && (
        <span className="inline-flex items-center gap-1.5 rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-900">
          <svg viewBox="0 0 24 24" className="size-3.5 text-emerald-700" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M20 6 9 17l-5-5" />
          </svg>
          Saved
        </span>
      )}
      {state === "error" && (
        <span className="inline-flex items-center gap-2 text-xs font-medium text-rose-800">
          Not saved
          <button type="button" onClick={onRetry} className={`rounded underline hover:text-rose-950 ${FOCUS_RING}`}>
            Retry
          </button>
        </span>
      )}
    </div>
  );
}

/**
 * The manager's control panel: how Aria sounds and what she is told. Changes are saved as they are made.
 * It is the "Voice settings" tab of /admin. (With `onClose` it is a side drawer instead.)
 */
export function SettingsPanel({ onClose }: { onClose?: () => void }) {
  const s = useSettings();
  const [confirmReset, setConfirmReset] = useState(false);
  const settings = s.data?.settings;
  const drawer = Boolean(onClose);

  const resetControl = settings ? (
    confirmReset ? (
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="font-medium text-stone-700">Reset every setting?</span>
        <button
          type="button"
          onClick={() => {
            setConfirmReset(false);
            void s.reset();
          }}
          className={`rounded-lg bg-stone-900 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-stone-800 ${FOCUS_RING}`}
        >
          Yes, reset
        </button>
        <button type="button" onClick={() => setConfirmReset(false)} className={BTN_SECONDARY}>
          Cancel
        </button>
      </div>
    ) : (
      <button type="button" onClick={() => setConfirmReset(true)} className={BTN_SECONDARY}>
        Reset to default
      </button>
    )
  ) : null;

  const toneSection = settings && (
    <Field label="Tone" field="tone" errors={s.fieldErrors}>
      <div role="radiogroup" aria-label="Tone" className="space-y-2">
        {TONES.map((tone) => (
          <Choice key={tone} selected={settings.tone === tone} onSelect={() => s.change({ tone })}>
            <span className="flex items-baseline justify-between gap-2">
              <span className="text-sm font-medium text-stone-900">{tone}</span>
              <span className="text-xs text-stone-600">{TONE_HINTS[tone].summary}</span>
            </span>
            <span className="mt-1 block text-xs text-stone-700">&ldquo;{TONE_HINTS[tone].example}&rdquo;</span>
            <span className="block text-xs text-stone-600">&ldquo;{TONE_HINTS[tone].hindiExample}&rdquo;</span>
          </Choice>
        ))}
      </div>
    </Field>
  );

  const instructionsSection = settings && (
    <Field
      label="Custom instructions"
      field="custom_instructions"
      errors={s.fieldErrors}
      value={`${[...settings.custom_instructions].length}/${MAX_INSTRUCTIONS_CHARS}`}
    >
      <textarea
        value={settings.custom_instructions}
        onChange={(event) => s.change({ custom_instructions: event.target.value }, true)}
        maxLength={MAX_INSTRUCTIONS_CHARS}
        rows={drawer ? 5 : 6}
        placeholder="For example: This week, mention free shipping on orders above 999 rupees."
        className={`w-full resize-y rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm leading-relaxed text-stone-900 placeholder:text-stone-500 focus:border-emerald-700 ${FOCUS_RING}`}
      />
      <p className="text-xs leading-relaxed text-stone-600">
        Offers and extra guidance go here. They sit below Aura&apos;s policies, so they cannot change a policy or skip an
        order check.
      </p>
    </Field>
  );

  const speedSection = settings && (
    <Field label="Speed" field="speed" errors={s.fieldErrors} value={`${settings.speed.toFixed(2)}x`}>
      <div className="pt-1">
        <input
          type="range"
          min={SPEED_MIN}
          max={SPEED_MAX}
          step={0.05}
          list="aria-speed-marks"
          value={settings.speed}
          onChange={(event) => s.change({ speed: Number(event.target.value) }, true)}
          aria-label="Speaking speed"
          className={`w-full cursor-pointer accent-emerald-700 ${FOCUS_RING}`}
        />
        <datalist id="aria-speed-marks">
          <option value="0.7" />
          <option value="1.0" />
          <option value="1.3" />
        </datalist>
        <div className="relative mt-1 h-5 font-mono text-xs tabular-nums text-stone-600" aria-hidden="true">
          <span className="absolute left-0 top-0 flex flex-col items-start">
            <span className="mb-0.5 h-1 w-px bg-stone-400" />
            0.7
          </span>
          <span className="absolute left-1/2 top-0 flex -translate-x-1/2 flex-col items-center">
            <span className="mb-0.5 h-1 w-px bg-stone-400" />
            1.0
          </span>
          <span className="absolute right-0 top-0 flex flex-col items-end">
            <span className="mb-0.5 h-1 w-px bg-stone-400" />
            1.3
          </span>
        </div>
      </div>
    </Field>
  );

  const voiceSection = settings && s.data && (
    <Field label="Voice" field="voice" errors={s.fieldErrors}>
      <div role="radiogroup" aria-label="Voice" className="space-y-2.5">
        {s.data.voices.map((voice) => {
          const selected = settings.voice === voice.key;
          const cleanDesc = cleanVoiceDescription(voice.description);
          return (
            <div
              key={voice.key}
              className={`flex items-center justify-between gap-3 rounded-lg border p-3 transition-colors duration-150 ${
                selected
                  ? "border-emerald-700 bg-emerald-50/50 ring-1 ring-emerald-700"
                  : "border-stone-200 bg-white hover:bg-stone-50"
              }`}
            >
              <button
                type="button"
                role="radio"
                aria-checked={selected}
                onClick={() => s.change({ voice: voice.key })}
                className={`min-w-0 flex-1 rounded-md text-left ${FOCUS_RING}`}
              >
                <span className="flex items-center gap-2 text-sm font-medium text-stone-900">
                  {selected && <span aria-hidden="true" className="size-1.5 shrink-0 rounded-full bg-emerald-700" />}
                  {voice.label}
                </span>
                {cleanDesc && <span className="mt-0.5 block text-xs text-stone-600">{cleanDesc}</span>}
              </button>
              <div className="shrink-0">
                <VoicePreviewButton voiceKey={voice.key} version={s.data!.preview.version} available={s.data!.preview.available} />
              </div>
            </div>
          );
        })}
      </div>
      {!s.data.preview.available && (
        <p className="text-xs text-stone-600">Previews need TTS_PROVIDER and that provider&apos;s API key on the web server.</p>
      )}
    </Field>
  );

  const languageSection = settings && (
    <Field label="Language" field="language" errors={s.fieldErrors}>
      <Segmented label="Language" options={LANGUAGES} value={settings.language} onSelect={(language) => s.change({ language })} />
    </Field>
  );

  const replyLengthSection = settings && (
    <Field label="Reply length" field="reply_length" errors={s.fieldErrors}>
      <Segmented
        label="Reply length"
        options={REPLY_LENGTHS}
        value={settings.reply_length}
        onSelect={(reply_length) => s.change({ reply_length })}
      />
    </Field>
  );

  return (
    <aside
      aria-label="Aria settings"
      className={
        drawer
          ? "fixed inset-y-0 right-0 z-30 flex w-[22rem] max-w-full flex-col border-l border-stone-200 bg-white shadow-xl lg:static lg:z-auto lg:shadow-none"
          : "flex w-full flex-col gap-4"
      }
      onKeyDown={(event) => event.key === "Escape" && onClose?.()}
    >
      <header
        className={
          drawer
            ? "flex items-center justify-between gap-2 border-b border-stone-100 px-4 py-3"
            : "flex flex-wrap items-center justify-between gap-3"
        }
      >
        <div>
          <h2 className="text-base font-medium text-stone-900">Aria settings</h2>
          <p className="text-xs text-stone-600">Changes apply from Aria&apos;s next reply, even during a call.</p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <SaveStatus state={s.saveState} onRetry={s.retry} />
          {!drawer && resetControl}
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close settings"
              className={`rounded-lg p-1.5 text-stone-600 hover:bg-stone-100 ${FOCUS_RING}`}
            >
              <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </button>
          )}
        </div>
      </header>

      <div className={drawer ? "min-h-0 flex-1 space-y-5 overflow-y-auto px-4 py-4" : "space-y-4"}>
        {s.loadError && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900">
            <p className="font-medium">Settings could not load</p>
            <p className="mt-0.5">{s.loadError}</p>
            <button type="button" onClick={() => void s.reload()} className={`mt-1.5 underline ${FOCUS_RING}`}>
              Try again
            </button>
          </div>
        )}
        {s.saveMessage && s.saveState === "error" && (
          <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-900">
            {s.saveMessage}
          </p>
        )}
        {!settings && !s.loadError && <p className="text-sm text-stone-600">Loading settings...</p>}

        {settings && s.data && (
          drawer ? (
            <>
              {toneSection}
              {instructionsSection}
              {speedSection}
              {voiceSection}
              {languageSection}
              {replyLengthSection}
              <div className="border-t border-stone-100 pt-4">{resetControl}</div>
            </>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2 lg:items-start">
              <div className="space-y-4">
                <div className={`${CARD_SURFACE} p-4 sm:p-5`}>{toneSection}</div>
                <div className={`${CARD_SURFACE} p-4 sm:p-5`}>{instructionsSection}</div>
              </div>
              <div className="space-y-4">
                <div className={`${CARD_SURFACE} p-4 sm:p-5`}>{speedSection}</div>
                <div className={`${CARD_SURFACE} p-4 sm:p-5`}>{voiceSection}</div>
                <div className={`${CARD_SURFACE} space-y-4 p-4 sm:p-5`}>
                  {languageSection}
                  <div className="border-t border-stone-100 pt-4">{replyLengthSection}</div>
                </div>
              </div>
            </div>
          )
        )}
      </div>
    </aside>
  );
}

function Field({
  label,
  field,
  errors,
  value,
  children,
}: {
  label: string;
  field: SettingsField;
  errors: Partial<Record<SettingsField, string>>;
  value?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="space-y-2">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-medium text-stone-900">{label}</h3>
        <span className="flex items-center gap-2 font-mono text-xs tabular-nums text-stone-600">
          {!APPLIES_LIVE[field] && (
            <span className="rounded-md border border-stone-200 bg-stone-100 px-2 py-0.5 font-sans font-medium text-stone-700">
              Applies from next call
            </span>
          )}
          {value}
        </span>
      </div>
      {children}
      {errors[field] && (
        <p role="alert" className="text-xs text-rose-800">
          {errors[field]}
        </p>
      )}
    </section>
  );
}

function Choice({ selected, onSelect, children }: { selected: boolean; onSelect: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onSelect}
      className={`w-full rounded-lg border px-3 py-2.5 text-left transition-colors duration-150 ${FOCUS_RING} ${
        selected
          ? "border-emerald-700 bg-emerald-50/50 ring-1 ring-emerald-700"
          : "border-stone-200 bg-white hover:bg-stone-50"
      }`}
    >
      {children}
    </button>
  );
}

function Segmented<T extends string>({
  label,
  options,
  value,
  onSelect,
}: {
  label: string;
  options: readonly T[];
  value: T;
  onSelect: (value: T) => void;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="grid grid-cols-2 gap-0.5 rounded-lg border border-stone-200 bg-stone-100/80 p-0.5 sm:flex">
      {options.map((option) => (
        <button
          key={option}
          type="button"
          role="radio"
          aria-checked={value === option}
          onClick={() => onSelect(option)}
          className={`flex-1 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors duration-150 ${FOCUS_RING_INSET} ${
            value === option
              ? "bg-white text-stone-900 shadow-[0_1px_2px_rgba(28,25,23,0.06)]"
              : "text-stone-600 hover:text-stone-900"
          }`}
        >
          {option}
        </button>
      ))}
    </div>
  );
}
