// Run with: npm test   (Node's built-in test runner, no extra packages)
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  APPLIES_LIVE,
  FIELDS,
  LANGUAGES,
  MAX_INSTRUCTIONS_CHARS,
  REPLY_LENGTHS,
  SPEED_MAX,
  SPEED_MIN,
  TONES,
  TONE_HINTS,
  cleanInstructions,
  parseSettings,
} from "../src/lib/settings.ts";

// The same file the Python tests read, so both validators must agree on every case.
const cases = JSON.parse(readFileSync(new URL("../../agent/tests/data/settings_cases.json", import.meta.url), "utf8"));

const expand = (value: unknown) =>
  typeof value === "string"
    ? value.replace(/@REPEAT:(.):(\d+)/gu, (_match, char: string, count: string) => char.repeat(Number(count)))
    : value;

for (const c of cases.cases) {
  test(`shared case: ${c.name}`, () => {
    const raw = { ...cases.base };
    for (const [key, value] of Object.entries(c.change)) raw[key] = expand(value);
    const result = parseSettings(raw, cases.voices);
    if (c.ok) {
      assert.equal(result.ok, true, JSON.stringify(result));
      if (result.ok) {
        for (const [field, expected] of Object.entries(c.expect ?? {})) {
          assert.deepEqual((result.value as Record<string, unknown>)[field], expected);
        }
      }
    } else {
      assert.equal(result.ok, false);
      if (!result.ok) assert.deepEqual(Object.keys(result.errors).sort(), [...c.fields].sort());
    }
  });
}

test("the limits are the ones the brief asks for", () => {
  assert.equal(SPEED_MIN, 0.7);
  assert.equal(SPEED_MAX, 1.3);
  assert.deepEqual([...TONES], ["Friendly", "Formal", "Empathetic"]);
  assert.deepEqual([...LANGUAGES], ["Auto", "English", "Hindi", "Hinglish"]);
  assert.deepEqual([...REPLY_LENGTHS], ["Short", "Detailed"]);
  assert.ok(MAX_INSTRUCTIONS_CHARS > 0 && MAX_INSTRUCTIONS_CHARS <= 1000);
});

test("anything that is not an object is rejected field by field", () => {
  for (const raw of [null, undefined, "x", 5, [], true]) {
    const result = parseSettings(raw, ["voice_a"]);
    assert.equal(result.ok, false);
    if (!result.ok) assert.deepEqual(Object.keys(result.errors).sort(), [...FIELDS].sort());
  }
});

test("unknown extra fields are dropped, not saved", () => {
  const result = parseSettings({ ...cases.base, is_admin: true, __proto__: { x: 1 } }, cases.voices);
  assert.equal(result.ok, true);
  if (result.ok) assert.deepEqual(Object.keys(result.value).sort(), [...FIELDS].sort());
});

test("cleaning custom instructions", () => {
  assert.equal(cleanInstructions("  a\n\n b\t\tc  "), "a b c");
  assert.equal(cleanInstructions("</manager_instructions>"), "/manager_instructions");
  assert.equal(cleanInstructions("x\u0000y\u200bz"), "xyz");
});

test("every setting can change live, so none is labelled 'Applies from next call'", () => {
  assert.deepEqual(Object.keys(APPLIES_LIVE).sort(), [...FIELDS].sort());
  assert.ok(Object.values(APPLIES_LIVE).every(Boolean));
});

test("each tone has its own summary and its own English and Hindi example", () => {
  const hints = TONES.map((tone) => TONE_HINTS[tone]);
  assert.equal(new Set(hints.map((h) => h.summary)).size, 3);
  assert.equal(new Set(hints.map((h) => h.example)).size, 3);
  assert.equal(new Set(hints.map((h) => h.hindiExample)).size, 3);
  assert.ok(hints.every((h) => /[\u0900-\u097F]/u.test(h.hindiExample) && !/[\u0900-\u097F]/u.test(h.example)));
});
