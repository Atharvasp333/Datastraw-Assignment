import assert from "node:assert/strict";
import { test } from "node:test";

import { DEFAULT_AGENT_NAME, resolveAgentName } from "../src/lib/agentName.ts";

test("the default is aria", () => {
  assert.equal(DEFAULT_AGENT_NAME, "aria");
  assert.equal(resolveAgentName({}), "aria");
  assert.equal(resolveAgentName({ AGENT_NAME: "" }), "aria");
  assert.equal(resolveAgentName({ AGENT_NAME: "   " }), "aria");
});

test("a test name is used as given, minus surrounding spaces", () => {
  assert.equal(resolveAgentName({ AGENT_NAME: "aria-dev" }), "aria-dev");
  assert.equal(resolveAgentName({ AGENT_NAME: "  aria_test.2 " }), "aria_test.2");
  assert.equal(resolveAgentName({ AGENT_NAME: "x".repeat(64) }), "x".repeat(64));
});

test("names with odd characters are refused, not guessed", () => {
  for (const bad of ["bad name", "x".repeat(65), "-start", "a/b", "a;b", "a\nb", "नाम", "a\u200b", "a,b"]) {
    assert.equal(resolveAgentName({ AGENT_NAME: bad }), null, JSON.stringify(bad));
  }
});
