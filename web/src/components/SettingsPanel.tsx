"use client";

import { useState } from "react";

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

const SAVE_TEXT: Record<SaveState, string> = { idle: "", saving: "Saving...", saved: "Saved", error: "Not saved" };

/**
 * The manager's control panel: how Aria sounds and what she is told. Changes are saved as they are made.
 * It is the "Voice settings" tab of /admin. (With `onClose` it is a side drawer instead.)
 */
export function SettingsPanel({ onClose }: { onClose?: () => void }) {
  const s = useSettings();
  const [confirmReset, setConfirmReset] = useState(false);
  const settings = s.data?.settings;

  return (
    <aside
      aria-label="Aria settings"
      className={
        onClose
          ? "fixed inset-y-0 right-0 z-30 flex w-[22rem] max-w-full flex-col border-l border-stone-200 bg-white shadow-xl lg:static lg:z-auto lg:shadow-none"
          : "mx-auto flex w-full max-w-xl flex-col rounded-2xl bg-white shadow-sm ring-1 ring-stone-200"
      }
      onKeyDown={(event) => event.key === "Escape" && onClose?.()}
    >
      <header className="flex items-center justify-between border-b border-stone-100 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-stone-900">Aria settings</h2>
          <p role="status" className={`text-xs ${s.saveState === "error" ? "text-rose-700" : "text-stone-500"}`}>
            {SAVE_TEXT[s.saveState]}
            {s.saveState === "error" && (
              <button type="button" onClick={s.retry} className="ml-2 underline">
                Retry
              </button>
            )}
          </p>
        </div>
        {onClose && (
          <button type="button" onClick={onClose} aria-label="Close settings" className="rounded-lg p-1.5 text-stone-500 hover:bg-stone-100">
            <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        )}
      </header>

      <div className={`space-y-5 px-4 py-4 ${onClose ? "min-h-0 flex-1 overflow-y-auto" : ""}`}>
        {s.loadError && (
          <div role="alert" className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-900 ring-1 ring-inset ring-rose-200">
            <p className="font-semibold">Settings could not load</p>
            <p className="mt-0.5">{s.loadError}</p>
            <button type="button" onClick={() => void s.reload()} className="mt-1 underline">
              Try again
            </button>
          </div>
        )}
        {s.saveMessage && s.saveState === "error" && (
          <p role="alert" className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-900 ring-1 ring-inset ring-rose-200">
            {s.saveMessage}
          </p>
        )}
        {!settings && !s.loadError && <p className="text-sm text-stone-500">Loading settings...</p>}

        {settings && s.data && (
          <>
            <p className="text-xs text-stone-500">Changes apply from Aria&apos;s next reply, even in the middle of a call.</p>

            <Field label="Speed" field="speed" errors={s.fieldErrors} value={`${settings.speed.toFixed(2)}x`}>
              <input
                type="range"
                min={SPEED_MIN}
                max={SPEED_MAX}
                step={0.05}
                value={settings.speed}
                onChange={(event) => s.change({ speed: Number(event.target.value) }, true)}
                aria-label="Speaking speed"
                className="w-full accent-emerald-700"
              />
              <div className="flex justify-between text-xs text-stone-500">
                <span>Slower</span>
                <span>Faster</span>
              </div>
            </Field>

            <Field label="Tone" field="tone" errors={s.fieldErrors}>
              <div role="radiogroup" aria-label="Tone" className="space-y-2">
                {TONES.map((tone) => (
                  <Choice key={tone} selected={settings.tone === tone} onSelect={() => s.change({ tone })}>
                    <span className="flex items-baseline justify-between">
                      <span className="text-sm font-medium text-stone-900">{tone}</span>
                      <span className="text-xs text-stone-500">{TONE_HINTS[tone].summary}</span>
                    </span>
                    <span className="mt-1 block text-xs text-stone-600">&ldquo;{TONE_HINTS[tone].example}&rdquo;</span>
                    <span className="block text-xs text-stone-600">&ldquo;{TONE_HINTS[tone].hindiExample}&rdquo;</span>
                  </Choice>
                ))}
              </div>
            </Field>

            <Field label="Voice" field="voice" errors={s.fieldErrors}>
              <div role="radiogroup" aria-label="Voice" className="space-y-2">
                {s.data.voices.map((voice) => (
                  <div key={voice.key}>
                    <Choice selected={settings.voice === voice.key} onSelect={() => s.change({ voice: voice.key })}>
                      <span className="block text-sm font-medium text-stone-900">{voice.label}</span>
                      <span className="block text-xs text-stone-600">{voice.description}</span>
                    </Choice>
                    <VoicePreviewButton voiceKey={voice.key} version={s.data!.preview.version} available={s.data!.preview.available} />
                  </div>
                ))}
              </div>
              {!s.data.preview.available && (
                <p className="text-xs text-stone-500">Previews need TTS_PROVIDER and that provider&apos;s API key on the web server.</p>
              )}
            </Field>

            <Field label="Language" field="language" errors={s.fieldErrors}>
              <Segmented
                label="Language"
                options={LANGUAGES}
                value={settings.language}
                onSelect={(language) => s.change({ language })}
              />
            </Field>

            <Field label="Reply length" field="reply_length" errors={s.fieldErrors}>
              <Segmented
                label="Reply length"
                options={REPLY_LENGTHS}
                value={settings.reply_length}
                onSelect={(reply_length) => s.change({ reply_length })}
              />
            </Field>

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
                rows={5}
                placeholder="For example: This week, mention free shipping on orders above 999 rupees."
                className="w-full resize-y rounded-lg border border-stone-300 px-3 py-2 text-sm text-stone-900 placeholder:text-stone-400 focus:border-emerald-600 focus:outline-none focus:ring-1 focus:ring-emerald-600"
              />
              <p className="text-xs text-stone-500">
                Offers and extra guidance go here. They sit below Aura&apos;s policies, so they cannot change a policy or
                skip an order check.
              </p>
            </Field>

            <div className="border-t border-stone-100 pt-4">
              {confirmReset ? (
                <div className="flex items-center gap-2 text-sm">
                  <span className="text-stone-700">Reset every setting?</span>
                  <button
                    type="button"
                    onClick={() => {
                      setConfirmReset(false);
                      void s.reset();
                    }}
                    className="rounded-lg bg-stone-800 px-3 py-1 text-xs font-medium text-white hover:bg-stone-700"
                  >
                    Yes, reset
                  </button>
                  <button type="button" onClick={() => setConfirmReset(false)} className="rounded-lg px-3 py-1 text-xs ring-1 ring-stone-300 hover:bg-stone-50">
                    Cancel
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setConfirmReset(true)}
                  className="rounded-lg px-3 py-1.5 text-xs font-medium text-stone-700 ring-1 ring-stone-300 transition hover:bg-stone-50"
                >
                  Reset to default
                </button>
              )}
            </div>
          </>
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
    <section className="space-y-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold text-stone-900">{label}</h3>
        <span className="flex items-center gap-2 text-xs text-stone-500">
          {!APPLIES_LIVE[field] && (
            <span className="rounded-full bg-amber-50 px-2 py-0.5 font-medium text-amber-800 ring-1 ring-inset ring-amber-200">
              Applies from next call
            </span>
          )}
          {value}
        </span>
      </div>
      {children}
      {errors[field] && (
        <p role="alert" className="text-xs text-rose-700">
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
      className={`w-full rounded-xl px-3 py-2 text-left ring-1 transition ${
        selected ? "bg-emerald-50 ring-emerald-600" : "bg-white ring-stone-200 hover:bg-stone-50"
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
    <div role="radiogroup" aria-label={label} className="flex rounded-lg bg-stone-100 p-0.5">
      {options.map((option) => (
        <button
          key={option}
          type="button"
          role="radio"
          aria-checked={value === option}
          onClick={() => onSelect(option)}
          className={`flex-1 rounded-md px-2 py-1 text-xs font-medium transition ${
            value === option ? "bg-white text-stone-900 shadow-sm" : "text-stone-600 hover:text-stone-900"
          }`}
        >
          {option}
        </button>
      ))}
    </div>
  );
}
